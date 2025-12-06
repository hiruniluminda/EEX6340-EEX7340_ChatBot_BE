"""
Configuration settings for E-commerce Customer Support Chatbot.
"""
import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


class DatabaseConfig:
    """Database configuration settings."""
    
    HOST: str = os.getenv('MYSQL_HOST', 'localhost')
    USER: str = os.getenv('MYSQL_USER', 'root')
    PASSWORD: str = os.getenv('MYSQL_PASSWORD', '20000624')
    DATABASE: str = os.getenv('MYSQL_DATABASE', 'ecommerce_chatbot')
    PORT: int = int(os.getenv('MYSQL_PORT', '3306'))


class RAGConfig:
    """RAG system configuration settings for E-commerce support."""
    
    # API Keys
    GROQ_API_KEY: str = os.getenv('GROQ_API_KEY', '')
    
    # Model settings - optimized for customer support
    EMBEDDING_MODEL: str = os.getenv('EMBEDDING_MODEL', 'all-MiniLM-L6-v2')
    LLM_MODEL: str = os.getenv('LLM_MODEL', 'llama-3.1-8b-instant')
    
    # Chunking settings
    CHUNK_SIZE: int = int(os.getenv('CHUNK_SIZE', '1000'))
    CHUNK_OVERLAP: int = int(os.getenv('CHUNK_OVERLAP', '150'))
    MIN_CHUNK_SIZE: int = int(os.getenv('MIN_CHUNK_SIZE', '100'))
    
    # Token management
    MAX_CONTEXT_TOKENS: int = int(os.getenv('MAX_CONTEXT_TOKENS', '4000'))
    MAX_RESPONSE_TOKENS: int = int(os.getenv('MAX_RESPONSE_TOKENS', '800'))
    
    # Search settings
    DEFAULT_TOP_K: int = int(os.getenv('DEFAULT_TOP_K', '6'))
    SIMILARITY_THRESHOLD: float = float(os.getenv('SIMILARITY_THRESHOLD', '0.15'))
    
    # File paths
    DATA_DIR: str = os.getenv('DATA_DIR', 'data')
    CACHE_DIR: str = os.path.join(DATA_DIR, 'cache')
    RAW_DATA_DIR: str = os.path.join(DATA_DIR, 'raw')
    PROCESSED_DATA_DIR: str = os.path.join(DATA_DIR, 'processed')
    ECOMMERCE_KB_DIR: str = os.path.join(RAW_DATA_DIR, 'ecommerce_docs')
    
    # Knowledge base files
    KB_FILE: str = os.path.join(CACHE_DIR, 'knowledge_base.pkl')
    FAISS_INDEX_FILE: str = os.path.join(CACHE_DIR, 'faiss_index.bin')
    HASH_FILE: str = os.path.join(CACHE_DIR, 'kb_hash.txt')
    DEFAULT_KB_FILE: str = os.path.join(ECOMMERCE_KB_DIR, 'ecommerce_policies.txt')


class AuthConfig:
    """Authentication configuration."""
    
    SECRET_KEY: str = os.getenv('JWT_SECRET_KEY', 'your-super-secret-key-change-in-production')
    ALGORITHM: str = 'HS256'
    ACCESS_TOKEN_EXPIRE_HOURS: int = 24


class APIConfig:
    """API configuration settings."""
    
    HOST: str = os.getenv('API_HOST', '0.0.0.0')
    PORT: int = int(os.getenv('API_PORT', '5000'))
    DEBUG: bool = os.getenv('DEBUG', 'False').lower() == 'true'
    RELOAD: bool = os.getenv('RELOAD', 'True').lower() == 'true'


def validate_config():
    """Validate that required configuration is present."""
    if not RAGConfig.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is required but not found in environment variables")
    
    # Create directories if they don't exist
    os.makedirs(RAGConfig.DATA_DIR, exist_ok=True)
    os.makedirs(RAGConfig.CACHE_DIR, exist_ok=True)
    os.makedirs(RAGConfig.RAW_DATA_DIR, exist_ok=True)
    os.makedirs(RAGConfig.PROCESSED_DATA_DIR, exist_ok=True)
    os.makedirs(RAGConfig.ECOMMERCE_KB_DIR, exist_ok=True)


# Validate configuration on import
validate_config()