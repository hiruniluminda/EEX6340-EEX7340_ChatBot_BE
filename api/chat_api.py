"""
Chat API endpoints for E-commerce Customer Support Chatbot.
"""
from flask import Blueprint, request, current_app
from datetime import datetime
import logging

from utils.response_utils import (
    create_success_response,
    create_error_response,
    validate_rag_system,
    validate_json_request,
    validate_search_params,
    log_api_request
)
from utils.AuthUtils import require_auth

chat_bp = Blueprint('chat', __name__)
logger = logging.getLogger(__name__)


@chat_bp.route('/chat', methods=['POST'])
@require_auth
def chat():
    """Send customer query and get AI response."""
    log_api_request('/chat', 'POST', request.remote_addr)
    
    user = request.current_user
    user_id = user['user_id']
    
    # Validate RAG system
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    try:
        data = request.get_json()
        
        # Validate request
        validation_error = validate_json_request(data, ['message'])
        if validation_error:
            return create_error_response(validation_error, 400)
        
        message = data['message'].strip()
        session_id = data.get('session_id')
        
        # Extract optional parameters
        top_k = data.get('top_k', 6)
        similarity_threshold = data.get('similarity_threshold', 0.15)
        
        # Validate search parameters
        param_error = validate_search_params(top_k, similarity_threshold)
        if param_error:
            return create_error_response(param_error, 400)
        
        # Create session if not provided
        if not session_id and current_app.db_manager:
            session_id = current_app.db_manager.create_chat_session(
                user_id=user_id,
                session_name=f"Chat {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            )
        
        # Verify session belongs to user
        if session_id and current_app.db_manager:
            session_owner = current_app.db_manager.get_session_owner(session_id)
            if session_owner != user_id:
                return create_error_response("Access denied to this chat session", 403)
        
        logger.info(f"Chat - User: {user_id}, Session: {session_id}, Query: {message[:100]}...")
        
        start_time = datetime.now()
        
        # Store original method
        original_method = current_app.rag_system.find_relevant_context
        
        def custom_find_context(query):
            return original_method(query, top_k=top_k, similarity_threshold=similarity_threshold)
        
        # Temporarily replace method
        current_app.rag_system.find_relevant_context = custom_find_context
        
        try:
            # Generate response
            response_text = current_app.rag_system.generate_response(message)
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # Store chat message in database
            if session_id and current_app.db_manager:
                current_app.db_manager.store_chat_message(
                    session_id=session_id,
                    user_id=user_id,
                    message=message,
                    response=response_text,
                    response_time_ms=int(processing_time * 1000),
                    context_chunks_count=top_k
                )
            
            response_data = {
                "response": response_text,
                "processing_time_seconds": round(processing_time, 3),
                "user_id": user_id,
                "session_id": session_id,
                "parameters_used": {
                    "top_k": top_k,
                    "similarity_threshold": similarity_threshold
                }
            }
            
            return create_success_response(response_data)
            
        finally:
            # Restore original method
            current_app.rag_system.find_relevant_context = original_method
        
    except Exception as e:
        logger.error(f"Error in chat for user {user_id}: {str(e)}")
        return create_error_response(f"Chat processing failed: {str(e)}")


@chat_bp.route('/chats', methods=['GET'])
@require_auth
def get_chat_sessions():
    """Get all chat sessions for the user."""
    log_api_request('/chats', 'GET', request.remote_addr)
    
    user = request.current_user
    user_id = user['user_id']
    
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    if not current_app.db_manager:
        return create_error_response("Database not available", 503)
    
    try:
        limit = request.args.get('limit', 50, type=int)
        
        if limit < 1 or limit > 100:
            return create_error_response("Limit must be between 1 and 100", 400)
        
        # Get sessions only for authenticated user
        sessions = current_app.db_manager.get_user_chat_sessions(user_id, limit)
        
        return create_success_response({
            "sessions": sessions,
            "total_count": len(sessions),
            "user_id": user_id,
            "limit": limit
        }, "Chat sessions retrieved successfully")
        
    except Exception as e:
        logger.error(f"Error getting chat sessions for user {user_id}: {str(e)}")
        return create_error_response(f"Failed to get chat sessions: {str(e)}")


@chat_bp.route('/chats', methods=['POST'])
@require_auth
def create_chat_session():
    """Create a new chat session."""
    log_api_request('/chats', 'POST', request.remote_addr)
    
    user = request.current_user
    user_id = user['user_id']
    
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    if not current_app.db_manager:
        return create_error_response("Database not available", 503)
    
    try:
        data = request.get_json() or {}
        session_name = data.get('session_name')
        
        # Validate session name
        if session_name and (len(session_name.strip()) == 0 or len(session_name) > 255):
            return create_error_response("Session name must be between 1 and 255 characters", 400)
        
        # Create session linked to user
        session_id = current_app.db_manager.create_chat_session(
            user_id=user_id,
            session_name=session_name
        )
        
        if session_id > 0:
            return create_success_response({
                "session_id": session_id,
                "user_id": user_id,
                "session_name": session_name or f"Chat {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            }, "Chat session created successfully", 201)
        else:
            return create_error_response("Failed to create chat session")
            
    except Exception as e:
        logger.error(f"Error creating chat session for user {user_id}: {str(e)}")
        return create_error_response(f"Failed to create chat session: {str(e)}")


@chat_bp.route('/chats/<int:session_id>', methods=['GET'])
@require_auth
def get_chat_history(session_id):
    """Get chat history for a specific session."""
    log_api_request(f'/chats/{session_id}', 'GET', request.remote_addr)
    
    user = request.current_user
    user_id = user['user_id']
    
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    if not current_app.db_manager:
        return create_error_response("Database not available", 503)
    
    try:
        # Verify session belongs to user
        session_owner = current_app.db_manager.get_session_owner(session_id)
        if session_owner != user_id:
            return create_error_response("Access denied to this chat session", 403)
        
        # Get messages for user's session
        messages = current_app.db_manager.get_chat_messages(user_id, session_id)
        
        return create_success_response({
            "session_id": session_id,
            "user_id": user_id,
            "messages": messages,
            "message_count": len(messages)
        }, "Chat history retrieved successfully")
        
    except Exception as e:
        logger.error(f"Error getting chat history for user {user_id}, session {session_id}: {str(e)}")
        return create_error_response(f"Failed to get chat history: {str(e)}")


@chat_bp.route('/chats/<int:session_id>', methods=['DELETE'])
@require_auth
def delete_chat_session(session_id):
    """Delete a chat session."""
    log_api_request(f'/chats/{session_id}', 'DELETE', request.remote_addr)
    
    user = request.current_user
    user_id = user['user_id']
    
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    if not current_app.db_manager:
        return create_error_response("Database not available", 503)
    
    try:
        # Delete session (includes user ownership check)
        success = current_app.db_manager.delete_chat_session(session_id, user_id)
        
        if success:
            return create_success_response({
                "session_id": session_id,
                "user_id": user_id,
                "deleted": True
            }, "Chat session deleted successfully")
        else:
            return create_error_response("Chat session not found or access denied", 404)
            
    except Exception as e:
        logger.error(f"Error deleting chat session for user {user_id}: {str(e)}")
        return create_error_response(f"Failed to delete chat session: {str(e)}")


@chat_bp.route('/chats/<int:session_id>/export', methods=['GET'])
@require_auth
def export_chat_session(session_id):
    """Export chat session as JSON."""
    log_api_request(f'/chats/{session_id}/export', 'GET', request.remote_addr)
    
    user = request.current_user
    user_id = user['user_id']
    
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    if not current_app.db_manager:
        return create_error_response("Database not available", 503)
    
    try:
        # Verify session belongs to user
        session_owner = current_app.db_manager.get_session_owner(session_id)
        if session_owner != user_id:
            return create_error_response("Access denied to this chat session", 403)
        
        # Get messages
        messages = current_app.db_manager.get_chat_messages(user_id, session_id)
        
        if not messages:
            return create_error_response("Chat session not found or has no messages", 404)
        
        # Format for export
        export_data = {
            "session_id": session_id,
            "user_id": user_id,
            "export_timestamp": datetime.now().isoformat(),
            "message_count": len(messages),
            "conversation": []
        }
        
        for msg in messages:
            if msg.get('message_type') == 'assistant' or msg.get('response'):
                export_data["conversation"].append({
                    "timestamp": msg['created_at'],
                    "customer_message": msg['message'],
                    "assistant_response": msg.get('response'),
                    "response_time_ms": msg.get('response_time_ms')
                })
        
        return create_success_response(export_data, "Chat session exported successfully")
        
    except Exception as e:
        logger.error(f"Error exporting chat session for user {user_id}: {str(e)}")
        return create_error_response(f"Failed to export chat session: {str(e)}")


@chat_bp.route('/stats', methods=['GET'])
@require_auth
def get_user_stats():
    """Get user chat statistics."""
    log_api_request('/stats', 'GET', request.remote_addr)
    
    user = request.current_user
    user_id = user['user_id']
    
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    if not current_app.db_manager:
        return create_error_response("Database not available", 503)
    
    try:
        days = request.args.get('days', 7, type=int)
        
        # Get user statistics
        stats = current_app.db_manager.get_user_statistics(user_id, days)
        
        return create_success_response(stats, "User statistics retrieved successfully")
        
    except Exception as e:
        logger.error(f"Error getting user statistics for {user_id}: {str(e)}")
        return create_error_response(f"Failed to get user statistics: {str(e)}")