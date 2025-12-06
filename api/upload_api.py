"""
File upload and document processing API endpoints.
"""
from flask import Blueprint, request, current_app
from werkzeug.utils import secure_filename
import os
from datetime import datetime
import logging

from utils.response_utils import (
    create_success_response,
    create_error_response,
    validate_rag_system,
    log_api_request
)
from utils.AuthUtils import require_auth

upload_bp = Blueprint('upload', __name__)
logger = logging.getLogger(__name__)


def allowed_file(filename, app):
    """Check if file has allowed extension."""
    return ('.' in filename and 
            filename.rsplit('.', 1)[1].lower() in app.config.get('ALLOWED_EXTENSIONS', {'pdf'}))


@upload_bp.route('/upload', methods=['POST'])
@require_auth
def upload_pdf():
    """
    Upload and process PDF file to add to knowledge base.
    
    Requires authentication.
    Accepts: multipart/form-data with 'file' field
    Returns: Processing status and updated system statistics
    """
    log_api_request('/upload', 'POST', request.remote_addr)
    
    # Validate RAG system availability
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    # Check if file is in request
    if 'file' not in request.files:
        return create_error_response("No file provided", 400)
    
    file = request.files['file']
    
    if file.filename == '':
        return create_error_response("No file selected", 400)
    
    if not file or not allowed_file(file.filename, current_app):
        return create_error_response(
            "Invalid file format. Only PDF files are allowed.", 
            400
        )
    
    try:
        # Secure the filename
        filename = secure_filename(file.filename)
        if not filename:
            return create_error_response("Invalid filename", 400)
        
        # Create unique filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        unique_filename = f"{timestamp}_{filename}"
        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
        
        # Save file
        file.save(file_path)
        logger.info(f"Uploaded file saved: {unique_filename}")
        
        # Get file size
        file_size = os.path.getsize(file_path)
        logger.info(f"Processing PDF: {unique_filename} ({file_size} bytes)")
        
        start_time = datetime.now()
        
        # Process PDF and add to knowledge base
        success = current_app.rag_system.update_knowledge_base_from_pdf(file_path)
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        if success:
            # Get updated stats
            stats = current_app.rag_system.get_system_stats()
            
            logger.info(f"Successfully processed PDF: {unique_filename} in {processing_time:.2f}s")
            
            return create_success_response({
                "filename": filename,
                "unique_filename": unique_filename,
                "file_size_bytes": file_size,
                "processing_time_seconds": round(processing_time, 3),
                "updated_stats": stats
            }, f"Knowledge base updated from PDF: {filename}")
        else:
            # Clean up file if processing failed
            if os.path.exists(file_path):
                os.remove(file_path)
            return create_error_response(
                "PDF content could not be processed or contained no valid text"
            )
            
    except Exception as e:
        # Clean up file in case of error
        try:
            if 'file_path' in locals() and os.path.exists(file_path):
                os.remove(file_path)
        except:
            pass
        
        logger.error(f"Error processing PDF upload: {str(e)}")
        return create_error_response(f"Failed to process PDF: {str(e)}")


@upload_bp.route('/upload/batch', methods=['POST'])
@require_auth
def upload_batch():
    """
    Upload multiple PDF files for batch processing.
    
    Requires authentication.
    Accepts: multipart/form-data with 'files' field (multiple files)
    Returns: Processing status for each file
    """
    log_api_request('/upload/batch', 'POST', request.remote_addr)
    
    is_valid, error_msg = validate_rag_system(current_app.rag_system)
    if not is_valid:
        return create_error_response(error_msg, 503)
    
    if 'files' not in request.files:
        return create_error_response("No files provided", 400)
    
    files = request.files.getlist('files')
    
    if not files or len(files) == 0:
        return create_error_response("No files selected", 400)
    
    if len(files) > 10:  # Limit batch size
        return create_error_response("Maximum 10 files allowed per batch", 400)
    
    try:
        results = []
        successful_uploads = 0
        total_start_time = datetime.now()
        
        for file in files:
            if not file.filename:
                continue
            
            if not allowed_file(file.filename, current_app):
                results.append({
                    "filename": file.filename,
                    "status": "error",
                    "message": "Invalid file format"
                })
                continue
            
            try:
                filename = secure_filename(file.filename)
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                unique_filename = f"{timestamp}_{filename}"
                file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
                
                # Save file
                file.save(file_path)
                file_size = os.path.getsize(file_path)
                
                # Process PDF
                file_start_time = datetime.now()
                success = current_app.rag_system.update_knowledge_base_from_pdf(file_path)
                file_processing_time = (datetime.now() - file_start_time).total_seconds()
                
                if success:
                    successful_uploads += 1
                    results.append({
                        "filename": filename,
                        "unique_filename": unique_filename,
                        "status": "success",
                        "file_size_bytes": file_size,
                        "processing_time_seconds": round(file_processing_time, 3)
                    })
                else:
                    # Clean up failed file
                    if os.path.exists(file_path):
                        os.remove(file_path)
                    results.append({
                        "filename": filename,
                        "status": "error",
                        "message": "PDF content could not be processed"
                    })
                    
            except Exception as file_error:
                results.append({
                    "filename": file.filename,
                    "status": "error",
                    "message": str(file_error)
                })
        
        total_processing_time = (datetime.now() - total_start_time).total_seconds()
        
        # Get updated stats if any files were processed
        updated_stats = None
        if successful_uploads > 0:
            updated_stats = current_app.rag_system.get_system_stats()
        
        return create_success_response({
            "results": results,
            "total_files": len(files),
            "successful_uploads": successful_uploads,
            "failed_uploads": len(files) - successful_uploads,
            "total_processing_time_seconds": round(total_processing_time, 3),
            "updated_stats": updated_stats
        }, f"Batch upload completed: {successful_uploads}/{len(files)} files processed successfully")
        
    except Exception as e:
        logger.error(f"Error in batch upload: {str(e)}")
        return create_error_response(f"Batch upload failed: {str(e)}")


@upload_bp.route('/upload/status', methods=['GET'])
def upload_status():
    """
    Get upload status and system capabilities.
    
    Public endpoint - no authentication required.
    Returns: Upload configuration and system readiness
    """
    log_api_request('/upload/status', 'GET', request.remote_addr)
    
    try:
        upload_folder = current_app.config['UPLOAD_FOLDER']
        max_file_size = current_app.config['MAX_CONTENT_LENGTH']
        allowed_extensions = current_app.config['ALLOWED_EXTENSIONS']
        
        upload_info = {
            "upload_folder_exists": os.path.exists(upload_folder),
            "max_file_size_bytes": max_file_size,
            "max_file_size_mb": round(max_file_size / (1024 * 1024), 2),
            "allowed_extensions": list(allowed_extensions),
            "upload_folder": upload_folder
        }
        
        # Check available disk space
        if os.path.exists(upload_folder):
            try:
                import shutil
                _, _, free = shutil.disk_usage(upload_folder)
                upload_info["available_disk_space_bytes"] = free
                upload_info["available_disk_space_mb"] = round(free / (1024 * 1024), 2)
            except (OSError, AttributeError):
                upload_info["available_disk_space"] = "unavailable"
        
        # RAG system readiness
        is_valid, error_msg = validate_rag_system(current_app.rag_system)
        upload_info["rag_system_ready"] = is_valid
        if not is_valid:
            upload_info["rag_system_error"] = error_msg
        
        return create_success_response({
            "upload_capabilities": upload_info,
            "processing_features": [
                "PDF text extraction",
                "Smart text chunking",
                "FAISS vector indexing",
                "Knowledge base integration",
                "Batch processing support"
            ]
        }, "Upload status retrieved successfully")
        
    except Exception as e:
        logger.error(f"Error getting upload status: {str(e)}")
        return create_error_response(f"Failed to get upload status: {str(e)}")


@upload_bp.route('/upload/history', methods=['GET'])
@require_auth
def upload_history():
    """
    Get upload history and statistics.
    
    Requires authentication.
    Returns: Upload history and document statistics
    """
    log_api_request('/upload/history', 'GET', request.remote_addr)
    
    try:
        # Get uploaded files from upload directory
        upload_folder = current_app.config['UPLOAD_FOLDER']
        
        if not os.path.exists(upload_folder):
            return create_success_response({
                "upload_history": [],
                "total_uploads": 0
            }, "No upload history found")
        
        uploads = []
        for filename in os.listdir(upload_folder):
            if filename.endswith('.pdf'):
                file_path = os.path.join(upload_folder, filename)
                file_stats = os.stat(file_path)
                
                uploads.append({
                    "filename": filename,
                    "size_bytes": file_stats.st_size,
                    "size_mb": round(file_stats.st_size / (1024 * 1024), 2),
                    "uploaded_at": datetime.fromtimestamp(file_stats.st_ctime).isoformat()
                })
        
        # Sort by upload time (newest first)
        uploads.sort(key=lambda x: x['uploaded_at'], reverse=True)
        
        # Get RAG system stats
        rag_stats = None
        if current_app.rag_system:
            rag_stats = current_app.rag_system.get_system_stats()
        
        return create_success_response({
            "upload_history": uploads,
            "total_uploads": len(uploads),
            "total_size_mb": round(sum(u['size_bytes'] for u in uploads) / (1024 * 1024), 2),
            "rag_system_stats": rag_stats
        }, "Upload history retrieved successfully")
        
    except Exception as e:
        logger.error(f"Error getting upload history: {str(e)}")
        return create_error_response(f"Failed to get upload history: {str(e)}")


@upload_bp.route('/upload/delete/<filename>', methods=['DELETE'])
@require_auth
def delete_upload(filename):
    """
    Delete an uploaded file.
    
    Requires authentication.
    Note: This only deletes the file, not the extracted knowledge from RAG system.
    """
    log_api_request(f'/upload/delete/{filename}', 'DELETE', request.remote_addr)
    
    try:
        # Secure the filename
        filename = secure_filename(filename)
        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        
        if not os.path.exists(file_path):
            return create_error_response("File not found", 404)
        
        # Delete the file
        os.remove(file_path)
        logger.info(f"Deleted uploaded file: {filename}")
        
        return create_success_response({
            "deleted_file": filename
        }, f"File {filename} deleted successfully")
        
    except Exception as e:
        logger.error(f"Error deleting file: {str(e)}")
        return create_error_response(f"Failed to delete file: {str(e)}")