"""
E-commerce RAG system for customer support chatbot.
"""
import os
import re
import numpy as np
import pickle
import hashlib
import faiss
from sentence_transformers import SentenceTransformer
from datetime import datetime
from typing import List, Dict, Optional
import logging
import groq

from config.settings import RAGConfig
from utils.text_chunker import TextChunker
from utils.token_manager import TokenManager
from database.manager import DatabaseManager

logger = logging.getLogger(__name__)


class EcommerceRAGSystem:
    """RAG system for E-commerce customer support chatbot."""
    
    def __init__(self, embedding_model: str = None, chunk_size: int = None, chunk_overlap: int = None):
        """Initialize E-commerce RAG system."""
        # Validate API key
        if not RAGConfig.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY not found in environment variables")
        
        self.client = groq.Groq(api_key=RAGConfig.GROQ_API_KEY)
        self.knowledge_base = []
        
        # Initialize components
        self.token_manager = TokenManager(
            model_name=RAGConfig.LLM_MODEL,
            max_context_tokens=RAGConfig.MAX_CONTEXT_TOKENS
        )
        
        self.chunker = TextChunker(
            max_chunk_size=chunk_size or RAGConfig.CHUNK_SIZE,
            overlap_size=chunk_overlap or RAGConfig.CHUNK_OVERLAP,
            min_chunk_size=RAGConfig.MIN_CHUNK_SIZE
        )
        
        # Initialize embedding model
        embedding_model = embedding_model or RAGConfig.EMBEDDING_MODEL
        logger.info(f"Loading embedding model: {embedding_model}")
        
        try:
            self.embedding_model = SentenceTransformer(embedding_model)
            self.embedding_dim = self.embedding_model.get_sentence_embedding_dimension()
            logger.info(f"Embedding model loaded with dimension: {self.embedding_dim}")
        except Exception as e:
            logger.error(f"Failed to load embedding model: {e}")
            raise
        
        # Initialize FAISS index
        self.faiss_index = faiss.IndexFlatIP(self.embedding_dim)
        self.faiss_index = faiss.IndexIDMap(self.faiss_index)
        
        # Initialize database manager
        try:
            self.db_manager = DatabaseManager()
        except Exception as e:
            logger.warning(f"Database initialization failed: {e}")
            self.db_manager = None
        
        # Load knowledge base
        self.load_knowledge_base()

    def _calculate_kb_hash(self) -> str:
        """Calculate hash of knowledge base."""
        kb_string = '\n'.join(self.knowledge_base)
        return hashlib.md5(kb_string.encode()).hexdigest()

    def _load_cached_data(self) -> bool:
        """Load cached knowledge base and FAISS index."""
        try:
            cache_files = [RAGConfig.KB_FILE, RAGConfig.FAISS_INDEX_FILE, RAGConfig.HASH_FILE]
            if not all(os.path.exists(f) for f in cache_files):
                logger.info("Cache files not found")
                return False
            
            with open(RAGConfig.KB_FILE, 'rb') as f:
                cached_kb = pickle.load(f)
            
            with open(RAGConfig.HASH_FILE, 'r') as f:
                cached_hash = f.read().strip()
            
            current_hash = hashlib.md5('\n'.join(cached_kb).encode()).hexdigest()
            
            if cached_hash == current_hash:
                self.knowledge_base = cached_kb
                self.faiss_index = faiss.read_index(RAGConfig.FAISS_INDEX_FILE)
                logger.info(f"Loaded cached KB with {len(self.knowledge_base)} chunks")
                return True
            else:
                logger.info("Cache hash mismatch")
                return False
                
        except Exception as e:
            logger.warning(f"Error loading cached data: {e}")
            return False

    def _save_cached_data(self):
        """Save knowledge base and index to cache."""
        try:
            os.makedirs(RAGConfig.CACHE_DIR, exist_ok=True)
            
            with open(RAGConfig.KB_FILE, 'wb') as f:
                pickle.dump(self.knowledge_base, f)
            
            faiss.write_index(self.faiss_index, RAGConfig.FAISS_INDEX_FILE)
            
            with open(RAGConfig.HASH_FILE, 'w') as f:
                f.write(self._calculate_kb_hash())
            
            logger.info("Knowledge base cached")
            
        except Exception as e:
            logger.error(f"Error saving cached data: {e}")

    def _generate_and_store_embeddings(self, texts: List[str], source_file: str = None):
        """Generate embeddings and store in FAISS."""
        logger.info(f"Generating embeddings for {len(texts)} chunks...")
        
        try:
            embeddings = self.embedding_model.encode(texts, show_progress_bar=True)
            embeddings = np.array(embeddings, dtype=np.float32)
            faiss.normalize_L2(embeddings)
            
            start_id = len(self.knowledge_base)
            ids = np.arange(start_id, start_id + len(texts), dtype=np.int64)
            self.faiss_index.add_with_ids(embeddings, ids)
            
            # Store in database if available
            if self.db_manager:
                for i, (text, embedding_id) in enumerate(zip(texts, ids)):
                    self.db_manager.store_support_document(
                        policy_type="knowledge_base",
                        title=f"Chunk {embedding_id}",
                        content=text,
                        metadata={"source": source_file or "default"}
                    )
            
            logger.info(f"Added {len(texts)} vectors to FAISS index")
            
        except Exception as e:
            logger.error(f"Error generating embeddings: {e}")
            raise

    def load_knowledge_base(self):
        """Load default E-commerce knowledge base."""
        if self._load_cached_data():
            return
        
        try:
            # Try to load default KB file
            if os.path.exists(RAGConfig.DEFAULT_KB_FILE):
                with open(RAGConfig.DEFAULT_KB_FILE, 'r', encoding='utf-8') as file:
                    content = file.read()
                
                self.knowledge_base = self.chunker.smart_chunk(content)
                logger.info(f"Loaded default KB with {len(self.knowledge_base)} chunks")
            else:
                # Create default E-commerce knowledge base
                default_content = self._get_default_ecommerce_kb()
                self.knowledge_base = self.chunker.smart_chunk(default_content)
                logger.info(f"Created default E-commerce KB with {len(self.knowledge_base)} chunks")
            
            if self.knowledge_base:
                self._generate_and_store_embeddings(self.knowledge_base, "default_ecommerce_kb")
                logger.info(f"Initialized FAISS index with {len(self.knowledge_base)} chunks")
                self._save_cached_data()
            
        except Exception as e:
            logger.error(f"Error loading knowledge base: {e}")

    def _get_default_ecommerce_kb(self) -> str:
        """Return default E-commerce knowledge base content."""
        return """
STORE POLICIES AND FREQUENTLY ASKED QUESTIONS

1. SHIPPING AND DELIVERY
Q: How long does shipping take?
A: Standard shipping takes 5-7 business days. Express shipping takes 2-3 business days. Same-day delivery is available in selected cities for orders placed before 12 PM.

Q: What are the shipping costs?
A: Standard shipping is free on orders above $50. For orders below $50, standard shipping costs $5.99. Express shipping is $12.99 regardless of order value.

Q: Do you ship internationally?
A: Yes, we ship to over 100 countries. International shipping times are 10-21 business days depending on location. International shipping costs vary by destination.

Q: Can I track my order?
A: Yes, you will receive a tracking number via email once your order ships. You can track your package on our website using the tracking number.

2. RETURNS AND REFUNDS
Q: What is your return policy?
A: We offer a 30-day money-back guarantee. Items must be unused and in original packaging. Return shipping is free for defective items; customers pay for other returns.

Q: How long does a refund take?
A: Once we receive your return, it takes 5-7 business days to process. Refunds are issued to the original payment method.

Q: Can I return items after 30 days?
A: No, all returns must be initiated within 30 days of purchase. Items received after 30 days cannot be accepted.

Q: What about defective items?
A: If you receive a defective item, contact us immediately with photos. We will send a replacement or refund immediately at no cost to you, including return shipping.

3. PAYMENT AND BILLING
Q: What payment methods do you accept?
A: We accept all major credit cards (Visa, MasterCard, American Express), PayPal, Apple Pay, Google Pay, and bank transfers.

Q: Is my payment information secure?
A: Yes, we use industry-standard SSL encryption. Your payment information is never stored on our servers and processed through PCI-compliant payment gateways.

Q: Can I save multiple payment methods?
A: Yes, you can save up to 5 payment methods in your account for faster checkout.

Q: Do you offer installment payments?
A: Yes, for orders over $100, we offer 3-month and 6-month installment plans with zero interest through our partner financing.

4. PRODUCT INFORMATION
Q: Are the products authentic?
A: Yes, all products are 100% authentic. We source directly from manufacturers and authorized distributors only.

Q: Do products come with warranties?
A: Most products come with manufacturer warranties ranging from 1-3 years. Extended warranty options are available at checkout.

Q: Can I check product availability before ordering?
A: Yes, on each product page, we show real-time inventory. Items marked as "In Stock" ship within 24 hours.

Q: Do you offer bulk discounts?
A: Yes, bulk orders (10+ items of same product) receive 10-20% discounts. Contact our sales team for custom quotes.

5. CUSTOMER ACCOUNTS
Q: How do I create an account?
A: Click "Sign Up" on our website and provide your email and desired password. You'll receive a confirmation email within minutes.

Q: Can I shop without creating an account?
A: Yes, we offer guest checkout for your convenience. However, creating an account helps track orders and saves your preferences.

Q: Can I change my account password?
A: Yes, go to Account Settings > Security > Change Password. You'll need to verify your identity first.

Q: How do I update my personal information?
A: Go to Account Settings > Profile Information to update your name, email, phone number, and address.

6. DISCOUNTS AND PROMOTIONS
Q: How do I apply a discount code?
A: Enter your discount code in the "Promo Code" field during checkout and click "Apply". The discount will be applied immediately.

Q: Are there student or senior discounts?
A: Yes, verified students and seniors receive 15% off with valid ID. Sign up for our Student Program on our website.

Q: Do you offer email-only deals?
A: Yes, subscribe to our newsletter for exclusive deals and early access to sales. We send deals every week, never more than twice weekly.

Q: How often do you have sales?
A: We have seasonal sales (Black Friday, Cyber Monday, New Year) and monthly promotions. Subscribe to our newsletter for announcements.

7. PRODUCT CATEGORIES AND RECOMMENDATIONS
We carry thousands of products across these categories:
- Electronics: Phones, Laptops, Tablets, Accessories
- Fashion: Men's, Women's, Children's Clothing and Shoes
- Home & Garden: Furniture, Decor, Kitchen, Bedding
- Sports & Outdoors: Equipment, Apparel, Footwear
- Books: Ebooks, Audiobooks, Physical Books
- Beauty & Personal Care: Skincare, Cosmetics, Hair Care

8. CUSTOMER SERVICE
Q: How can I contact customer support?
A: Email: support@ecommerce.com | Phone: 1-800-SHOP-123 | Live Chat: Available 24/7 on our website

Q: What are your business hours?
A: Email support: Mon-Fri 9 AM-6 PM EST | Phone support: Mon-Fri 8 AM-8 PM EST | Live Chat: 24/7

Q: Can I email a complaint?
A: Yes, send complaints to complaints@ecommerce.com. We respond within 24 hours.

Q: Do you offer price matching?
A: Yes, we match competitor prices on identical items. Contact us with the competitor's price link.
"""

    def find_relevant_context(self, query: str, top_k: int = None, 
                             similarity_threshold: float = None) -> str:
        """Find relevant context using FAISS vector similarity."""
        top_k = top_k or RAGConfig.DEFAULT_TOP_K
        similarity_threshold = similarity_threshold or RAGConfig.SIMILARITY_THRESHOLD
        
        if not self.knowledge_base or self.faiss_index.ntotal == 0:
            logger.warning("No knowledge base available")
            return ""
        
        try:
            query_embedding = self.embedding_model.encode([query])
            query_embedding = np.array(query_embedding, dtype=np.float32)
            faiss.normalize_L2(query_embedding)
            
            search_k = min(top_k * 3, self.faiss_index.ntotal)
            scores, indices = self.faiss_index.search(query_embedding, search_k)
            
            relevant_chunks = []
            for score, idx in zip(scores[0], indices[0]):
                if idx != -1 and score >= similarity_threshold:
                    relevant_chunks.append(self.knowledge_base[idx])
            
            if not relevant_chunks and indices[0][0] != -1:
                best_idx = indices[0][0]
                relevant_chunks = [self.knowledge_base[best_idx]]
            
            system_prompt = self._get_system_prompt()
            truncated_context = self.token_manager.truncate_context(relevant_chunks, query, system_prompt)
            
            return truncated_context
            
        except Exception as e:
            logger.error(f"Error in FAISS retrieval: {e}")
            return ""

    def _get_system_prompt(self) -> str:
        """Get system prompt for LLM."""
        return """You are a helpful E-commerce Customer Support Assistant. Your role is to:
1. Provide accurate information about products, orders, shipping, and policies
2. Help customers with returns, refunds, and complaints
3. Offer product recommendations based on customer needs
4. Be professional, courteous, and solution-focused
5. If you don't know the answer, provide the customer service contact information
6. Maintain a conversational tone while being informative

Always be helpful and focus on resolving customer issues."""

    def _create_user_prompt(self, query: str, context: str) -> str:
        """Create user prompt with context."""
        if context:
            return f"""Based on our store policies and information provided:

{context}

Customer Question: {query}

Please provide a helpful response addressing their question directly and completely."""
        else:
            return f"""Customer Question: {query}

Please provide a helpful response about our products and services. If you need specific information, suggest contacting our customer support team."""

    def generate_response(self, query: str) -> str:
        """Generate response using RAG approach."""
        start_time = datetime.now()
        
        try:
            context = self.find_relevant_context(query)
            
            system_prompt = self._get_system_prompt()
            user_prompt = self._create_user_prompt(query, context)
            
            total_tokens = self.token_manager.estimate_response_tokens(context, query, system_prompt)
            
            if total_tokens > 5500:
                logger.warning("Close to token limit, reducing context")
                context_lines = context.split('\n\n')
                context = '\n\n'.join(context_lines[:2])
                user_prompt = self._create_user_prompt(query, context)
            
            response = self.client.chat.completions.create(
                model=RAGConfig.LLM_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=RAGConfig.MAX_RESPONSE_TOKENS,
                temperature=0.7
            )
            
            response_text = response.choices[0].message.content
            response_time = (datetime.now() - start_time).total_seconds() * 1000
            
            if self.db_manager:
                chunks_count = len(context.split('\n\n')) if context else 0
                self.db_manager.log_customer_query(
                    query, response_text, "general", 
                    response_time_ms=int(response_time)
                )
            
            return response_text
            
        except Exception as e:
            error_msg = f"I'm sorry, I encountered an error: {str(e)}. Please contact our support team at support@ecommerce.com"
            logger.error(f"Error generating response: {e}")
            return error_msg

    def get_system_stats(self) -> Dict:
        """Get system statistics."""
        return {
            "total_chunks": len(self.knowledge_base),
            "faiss_index_size": self.faiss_index.ntotal if self.faiss_index else 0,
            "embedding_dimension": self.embedding_dim,
            "embedding_model": RAGConfig.EMBEDDING_MODEL,
            "llm_model": RAGConfig.LLM_MODEL,
            "database_connected": self.db_manager is not None and self.db_manager.connection is not None,
            "max_context_tokens": self.token_manager.max_context_tokens,
            "system_type": "E-commerce Customer Support"
        }

    """
Add this method to your EcommerceRAGSystem class in core/rag_system.py
"""

    def update_knowledge_base_from_pdf(self, file_path: str) -> bool:
        """
        Extract text from PDF and add to knowledge base.
        
        Args:
            file_path (str): Path to PDF file
            
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Import PDF utility
            from utils.pdf_extractor import extract_text_from_pdf, get_pdf_metadata
            
            # Get PDF metadata
            metadata = get_pdf_metadata(file_path)
            if metadata:
                logger.info(f"Processing PDF: {metadata.get('page_count', 0)} pages")
            
            # Extract text from PDF
            logger.info(f"Extracting text from PDF: {file_path}")
            pdf_text = extract_text_from_pdf(file_path)
            
            if not pdf_text or len(pdf_text.strip()) < 50:
                logger.warning(f"No meaningful text extracted from PDF: {file_path}")
                return False
            
            logger.info(f"Extracted {len(pdf_text)} characters from PDF")
            
            # Chunk the text
            logger.info("Chunking PDF text...")
            new_chunks = self.chunker.smart_chunk(pdf_text)
            
            if not new_chunks:
                logger.warning("No valid chunks created from PDF")
                return False
            
            logger.info(f"Created {len(new_chunks)} chunks from PDF")
            
            # Get source filename
            import os
            source_file = os.path.basename(file_path)
            
            # Generate embeddings and add to FAISS index
            self._generate_and_store_embeddings(new_chunks, source_file)
            
            # Add to knowledge base
            self.knowledge_base.extend(new_chunks)
            
            # Save updated cache
            self._save_cached_data()
            
            logger.info(f"Successfully added {len(new_chunks)} chunks from PDF to knowledge base")
            logger.info(f"Total knowledge base size: {len(self.knowledge_base)} chunks")
            
            return True
            
        except Exception as e:
            logger.error(f"Error processing PDF {file_path}: {str(e)}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return False
    
    
    def clear_knowledge_base(self):
        """
        Clear the entire knowledge base and reset FAISS index.
        Use with caution!
        """
        try:
            logger.warning("Clearing knowledge base...")
            
            # Reset knowledge base
            self.knowledge_base = []
            
            # Reset FAISS index
            self.faiss_index = faiss.IndexFlatIP(self.embedding_dim)
            self.faiss_index = faiss.IndexIDMap(self.faiss_index)
            
            # Clear cache files
            import os
            cache_files = [RAGConfig.KB_FILE, RAGConfig.FAISS_INDEX_FILE, RAGConfig.HASH_FILE]
            for cache_file in cache_files:
                if os.path.exists(cache_file):
                    os.remove(cache_file)
            
            logger.info("Knowledge base cleared successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error clearing knowledge base: {e}")
            return False
    
    
    def get_knowledge_base_info(self) -> dict:
        """
        Get detailed information about the knowledge base.
        
        Returns:
            dict: Knowledge base information
        """
        try:
            chunk_stats = self.chunker.get_chunk_stats(self.knowledge_base)
            
            return {
                "total_chunks": len(self.knowledge_base),
                "faiss_index_size": self.faiss_index.ntotal if self.faiss_index else 0,
                "chunk_statistics": chunk_stats,
                "embedding_model": RAGConfig.EMBEDDING_MODEL,
                "embedding_dimension": self.embedding_dim,
                "chunk_size": self.chunker.max_chunk_size,
                "chunk_overlap": self.chunker.overlap_size,
                "database_connected": self.db_manager is not None and self.db_manager.connection is not None
            }
            
        except Exception as e:
            logger.error(f"Error getting knowledge base info: {e}")
            return {}

    def __del__(self):
        """Cleanup."""
        if hasattr(self, 'db_manager') and self.db_manager:
            self.db_manager.close()