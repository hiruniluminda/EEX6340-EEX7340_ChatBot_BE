"""
Database manager for E-commerce Chatbot with user authentication.
"""
import mysql.connector
from mysql.connector import Error
from datetime import datetime
import json
import hashlib
from typing import List, Dict, Optional
import logging
import uuid

from config.settings import DatabaseConfig

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages database connections and operations with user support."""
    
    def __init__(self):
        """Initialize database manager."""
        self.connection = None
        self.db_name = DatabaseConfig.DATABASE
        self.connect()
        self.setup_tables()

    def connect(self):
        """Connect to MySQL server and create database if needed."""
        try:
            temp_connection = mysql.connector.connect(
                host=DatabaseConfig.HOST,
                user=DatabaseConfig.USER,
                password=DatabaseConfig.PASSWORD,
                port=DatabaseConfig.PORT
            )
            logger.info("Connected to MySQL server")

            cursor = temp_connection.cursor()
            cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{self.db_name}`")
            logger.info(f"Database `{self.db_name}` ensured")
            cursor.close()
            temp_connection.close()

            self.connection = mysql.connector.connect(
                host=DatabaseConfig.HOST,
                database=self.db_name,
                user=DatabaseConfig.USER,
                password=DatabaseConfig.PASSWORD,
                port=DatabaseConfig.PORT
            )
            logger.info(f"Connected to database `{self.db_name}`")

        except Error as e:
            logger.error(f"MySQL connection error: {e}")
            self.connection = None

    def setup_tables(self):
        """Create necessary tables for chatbot."""
        if not self.connection:
            logger.warning("No connection: Skipping table setup")
            return
        
        try:
            cursor = self.connection.cursor()
            
            # Users table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id VARCHAR(36) PRIMARY KEY,
                    email VARCHAR(255) UNIQUE NOT NULL,
                    username VARCHAR(100) NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    full_name VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE,
                    INDEX idx_email (email),
                    INDEX idx_created_at (created_at)
                )
            """)
            
            # Product knowledge base documents
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS product_documents (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    category VARCHAR(100),
                    product_name VARCHAR(255),
                    content LONGTEXT NOT NULL,
                    source VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    embedding_vector_id INT,
                    metadata JSON,
                    INDEX idx_category (category),
                    INDEX idx_product_name (product_name)
                )
            """)
            
            # Order policies and FAQs
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS support_policies (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    policy_type VARCHAR(100),
                    title VARCHAR(255) NOT NULL,
                    content LONGTEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    embedding_vector_id INT,
                    metadata JSON,
                    INDEX idx_policy_type (policy_type)
                )
            """)
            
            # Chat sessions with user tracking
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id VARCHAR(36) NOT NULL,
                    session_name VARCHAR(255),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    is_active BOOLEAN DEFAULT TRUE,
                    message_count INT DEFAULT 0,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    INDEX idx_user_id (user_id),
                    INDEX idx_created_at (created_at)
                )
            """)
            
            # Chat messages
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    session_id INT NOT NULL,
                    user_id VARCHAR(36) NOT NULL,
                    message TEXT NOT NULL,
                    response LONGTEXT,
                    message_type ENUM('customer', 'assistant') NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    response_time_ms INT,
                    context_chunks_count INT,
                    similarity_threshold FLOAT,
                    top_k INT,
                    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    INDEX idx_session_id (session_id),
                    INDEX idx_user_id (user_id),
                    INDEX idx_created_at (created_at)
                )
            """)
            
            # Customer queries log
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS customer_queries (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id VARCHAR(36),
                    query TEXT NOT NULL,
                    response LONGTEXT,
                    query_category VARCHAR(100),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    response_time_ms INT,
                    relevance_score FLOAT,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
                    INDEX idx_user_id (user_id),
                    INDEX idx_query_category (query_category),
                    INDEX idx_created_at (created_at)
                )
            """)
            
            self.connection.commit()
            logger.info("Database tables setup complete")
            
        except Error as e:
            logger.error(f"Error setting up tables: {e}")

    # ============ User Management ============
    
    def create_user(self, email: str, username: str, password_hash: str, full_name: str = None) -> Optional[str]:
        """Create a new user."""
        if not self.connection:
            return None
        
        try:
            user_id = str(uuid.uuid4())
            cursor = self.connection.cursor()
            cursor.execute("""
                INSERT INTO users (id, email, username, password_hash, full_name)
                VALUES (%s, %s, %s, %s, %s)
            """, (user_id, email, username, password_hash, full_name))
            
            self.connection.commit()
            logger.info(f"Created user: {email}")
            return user_id
            
        except Error as e:
            logger.error(f"Error creating user: {e}")
            return None

    def get_user_by_email(self, email: str) -> Optional[Dict]:
        """Get user by email."""
        if not self.connection:
            return None
        
        try:
            cursor = self.connection.cursor(dictionary=True)
            cursor.execute("""
                SELECT * FROM users WHERE email = %s
            """, (email,))
            
            return cursor.fetchone()
            
        except Error as e:
            logger.error(f"Error fetching user: {e}")
            return None

    def get_user_by_id(self, user_id: str) -> Optional[Dict]:
        """Get user by ID."""
        if not self.connection:
            return None
        
        try:
            cursor = self.connection.cursor(dictionary=True)
            cursor.execute("""
                SELECT id, email, username, full_name, created_at FROM users WHERE id = %s
            """, (user_id,))
            
            return cursor.fetchone()
            
        except Error as e:
            logger.error(f"Error fetching user: {e}")
            return None

    # ============ Chat Sessions ============
    
    def create_chat_session(self, user_id: str, session_name: str = None) -> int:
        """Create a new chat session for user."""
        if not self.connection:
            return -1
        
        if not session_name:
            session_name = f"Support Chat {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                INSERT INTO chat_sessions (user_id, session_name) VALUES (%s, %s)
            """, (user_id, session_name))
            
            self.connection.commit()
            session_id = cursor.lastrowid
            logger.info(f"Created chat session: {session_id} for user: {user_id}")
            return session_id
            
        except Error as e:
            logger.error(f"Error creating chat session: {e}")
            return -1

    def get_user_chat_sessions(self, user_id: str, limit: int = 50) -> List[Dict]:
        """Get all chat sessions for user."""
        if not self.connection:
            return []
        
        try:
            cursor = self.connection.cursor(dictionary=True)
            cursor.execute("""
                SELECT id, session_name, created_at, updated_at, message_count
                FROM chat_sessions 
                WHERE user_id = %s AND is_active = TRUE
                ORDER BY updated_at DESC 
                LIMIT %s
            """, (user_id, limit))
            
            sessions = cursor.fetchall()
            for session in sessions:
                session['created_at'] = session['created_at'].isoformat()
                session['updated_at'] = session['updated_at'].isoformat()
            
            return sessions
            
        except Error as e:
            logger.error(f"Error getting chat sessions: {e}")
            return []

    def get_session_owner(self, session_id: int) -> Optional[str]:
        """Get owner of session."""
        if not self.connection:
            return None
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                SELECT user_id FROM chat_sessions WHERE id = %s AND is_active = TRUE
            """, (session_id,))
            
            result = cursor.fetchone()
            return result[0] if result else None
            
        except Error as e:
            logger.error(f"Error getting session owner: {e}")
            return None

    def delete_chat_session(self, session_id: int, user_id: str) -> bool:
        """Delete user's chat session."""
        if not self.connection:
            return False
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                UPDATE chat_sessions 
                SET is_active = FALSE 
                WHERE id = %s AND user_id = %s
            """, (session_id, user_id))
            
            self.connection.commit()
            return cursor.rowcount > 0
            
        except Error as e:
            logger.error(f"Error deleting chat session: {e}")
            return False

    # ============ Chat Messages ============
    
    def store_chat_message(self, session_id: int, user_id: str, message: str, 
                          response: str = None, response_time_ms: int = None,
                          context_chunks_count: int = None) -> int:
        """Store chat message."""
        if not self.connection:
            return -1
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                INSERT INTO chat_messages 
                (session_id, user_id, message, response, message_type, response_time_ms, context_chunks_count)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (session_id, user_id, message, response, 'assistant', response_time_ms, context_chunks_count))
            
            cursor.execute("""
                UPDATE chat_sessions 
                SET message_count = message_count + 1, updated_at = NOW()
                WHERE id = %s AND user_id = %s
            """, (session_id, user_id))
            
            self.connection.commit()
            return cursor.lastrowid
            
        except Error as e:
            logger.error(f"Error storing chat message: {e}")
            return -1

    def get_chat_messages(self, user_id: str, session_id: int) -> List[Dict]:
        """Get all messages in a session."""
        if not self.connection:
            return []
        
        try:
            cursor = self.connection.cursor(dictionary=True)
            cursor.execute("""
                SELECT id, message, response, message_type, created_at, response_time_ms
                FROM chat_messages 
                WHERE session_id = %s AND user_id = %s 
                ORDER BY created_at ASC
            """, (session_id, user_id))
            
            messages = cursor.fetchall()
            for msg in messages:
                msg['created_at'] = msg['created_at'].isoformat()
            
            return messages
            
        except Error as e:
            logger.error(f"Error getting chat messages: {e}")
            return []

    # ============ Support Documents ============
    
    def store_support_document(self, policy_type: str, title: str, content: str, metadata: dict = None) -> int:
        """Store support policy or FAQ document."""
        if not self.connection:
            return -1
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                INSERT INTO support_policies (policy_type, title, content, metadata)
                VALUES (%s, %s, %s, %s)
            """, (policy_type, title, content, json.dumps(metadata) if metadata else None))
            
            self.connection.commit()
            return cursor.lastrowid
            
        except Error as e:
            logger.error(f"Error storing support document: {e}")
            return -1

    def get_support_documents(self, policy_type: str = None) -> List[Dict]:
        """Get support policies and FAQs."""
        if not self.connection:
            return []
        
        try:
            cursor = self.connection.cursor(dictionary=True)
            if policy_type:
                cursor.execute("""
                    SELECT * FROM support_policies WHERE policy_type = %s
                """, (policy_type,))
            else:
                cursor.execute("SELECT * FROM support_policies")
            
            return cursor.fetchall()
            
        except Error as e:
            logger.error(f"Error getting support documents: {e}")
            return []

    # ============ Analytics ============
    
    def log_customer_query(self, query: str, response: str, query_category: str = None,
                          user_id: str = None, response_time_ms: int = None) -> int:
        """Log customer query for analytics."""
        if not self.connection:
            return -1
        
        try:
            cursor = self.connection.cursor()
            cursor.execute("""
                INSERT INTO customer_queries 
                (user_id, query, response, query_category, response_time_ms)
                VALUES (%s, %s, %s, %s, %s)
            """, (user_id, query, response, query_category, response_time_ms))
            
            self.connection.commit()
            return cursor.lastrowid
            
        except Error as e:
            logger.error(f"Error logging query: {e}")
            return -1

    def get_user_statistics(self, user_id: str, days: int = 7) -> Dict:
        """Get user statistics."""
        if not self.connection:
            return {}
        
        try:
            cursor = self.connection.cursor()
            
            cursor.execute("""
                SELECT COUNT(*) as session_count, SUM(message_count) as total_messages
                FROM chat_sessions 
                WHERE user_id = %s AND is_active = TRUE
                AND created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (user_id, days))
            
            session_stats = cursor.fetchone()
            
            cursor.execute("""
                SELECT AVG(response_time_ms) FROM chat_messages 
                WHERE user_id = %s AND response_time_ms IS NOT NULL
                AND created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
            """, (user_id, days))
            
            avg_response_time = cursor.fetchone()[0]
            
            return {
                "user_id": user_id,
                "session_count": session_stats[0] or 0,
                "total_messages": session_stats[1] or 0,
                "avg_response_time_ms": int(avg_response_time) if avg_response_time else 0,
                "period_days": days
            }
            
        except Error as e:
            logger.error(f"Error getting user statistics: {e}")
            return {}

    def close(self):
        """Close database connection."""
        if self.connection:
            self.connection.close()
            logger.info("Database connection closed")

    def __del__(self):
        """Cleanup when object is destroyed."""
        self.close()