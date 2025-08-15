import os
import json
import time
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime
from flask import Flask, request, jsonify, render_template, redirect, url_for, flash, session
import requests
from composio import Composio
from routes import create_api_blueprint
import openai
import google.generativeai as genai
import re
import numpy as np
try:
    from sentence_transformers import SentenceTransformer
except Exception:
    SentenceTransformer = None
import PyPDF2
import io
import base64 
# Load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

# API Keys from environment variables
API_KEYS = {
    "COMPOSIO_API_KEY": os.getenv("COMPOSIO_API_KEY"),
    "OPENAI_API_KEY": os.getenv("OPENAI_API_KEY"),
    "GEMINI_API_KEY": os.getenv("GEMINI_API_KEY")
}

# Validate that required API keys are present
missing_keys = [key for key, value in API_KEYS.items() if not value]
if missing_keys:
    raise ValueError(f"Missing required environment variables: {', '.join(missing_keys)}. Please check your .env file.")

# Configuration from environment variables
CONFIG = {
    "SUPPORTED_APPS": os.getenv("SUPPORTED_APPS", "notion").split(","),
    "AUTH_CONFIG_IDS": {
        "notion": os.getenv("AUTH_CONFIG_IDS_NOTION", "ac_HNnMMq5ZoIad"),
    },
    "RETRY_CONFIG": {
        "max_retries": 3,
        "initial_delay": 1,
        "max_delay": 10,
        "backoff_multiplier": 2
    },
    "GEMINI_MODELS": [
        "gemini-1.5-pro",
        "gemini-1.5-flash", 
        "gemini-pro"
    ]
}

# Writing Style Fingerprint TTL (7 days)
STYLE_FINGERPRINT_TTL_SECONDS = 7 * 24 * 60 * 60

# Embedding-based context selection config
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
TOP_K_CONTEXT_CHUNKS = 15  # Increased from 8 to capture more context
MAX_CONTEXT_CHARS = 4000   # Increased from 1800 to allow more content
CONTEXT_CHUNK_SIZE = 800   # Increased from 600 for better context chunks
CONTEXT_CHUNK_OVERLAP = 150 # Increased from 80 for better continuity

# Set up API keys
os.environ["COMPOSIO_API_KEY"] = API_KEYS["COMPOSIO_API_KEY"]
openai.api_key = API_KEYS["OPENAI_API_KEY"]
genai.configure(api_key=API_KEYS["GEMINI_API_KEY"])

# Initialize Flask app
app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")

# Add CORS support for frontend integration
@app.after_request
def after_request(response):
    """Add CORS headers to all responses"""
    # Get the origin from request headers
    origin = request.headers.get('Origin', '')
    
    # Allow specific origins
    allowed_origins = [
        'http://localhost:3000',           # Local development
        'https://www.sendlume.com',        # Production frontend
        'https://sendlume.com',            # Production frontend (without www)
        'https://sendlumetrial.vercel.app' # Vercel deployment
    ]
    
    # Check if origin is allowed
    if origin in allowed_origins:
        response.headers.add('Access-Control-Allow-Origin', origin)
        response.headers.add('Access-Control-Allow-Credentials', 'true')
    
    # Add other CORS headers
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization,X-Requested-With')
    response.headers.add('Access-Control-Allow-Methods', 'GET,POST,PUT,DELETE,OPTIONS,PATCH')
    response.headers.add('Access-Control-Max-Age', '86400')  # 24 hours
    
    # Handle preflight requests
    if request.method == 'OPTIONS':
        print(f"🔧 CORS Preflight: {request.method} {request.path} from {origin}")
        return response
    
    # Debug logging for CORS requests
    print(f"🌐 CORS Request: {request.method} {request.path} from {origin}")
    
    return response

# Preflight handler removed - now handled in each endpoint

# External Node API configuration (for analysis storage and email)
# Try to load from python.env file if env vars not set
try:
    with open('python.env', 'r') as f:
        for line in f:
            if '=' in line and not line.startswith('#'):
                key, value = line.strip().split('=', 1)
                if key not in os.environ:
                    os.environ[key] = value
except FileNotFoundError:
    pass

NODE_API_BASE = os.getenv("NODE_API_BASE", "http://localhost:3001")
NODE_API_KEY = os.getenv("NODE_API_KEY", "")  # same as Node SERVICE_API_KEY

print(f"🔧 Python startup: NODE_API_BASE={NODE_API_BASE}")
print(f"🔧 Python startup: NODE_API_KEY set={bool(NODE_API_KEY)}")

def _node_headers(user_id: Optional[str] = None) -> Dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if NODE_API_KEY:
        headers["Authorization"] = f"Bearer {NODE_API_KEY}"
    if user_id:
        headers["x-user-id"] = user_id
    return headers

def node_save_analysis(user_id: str, analysis: Dict[str, Any]) -> Dict[str, Any]:
    """Save AI analysis to Node → Mongo cache for the given user."""
    url = f"{NODE_API_BASE}/api/analyze/save-analysis"
    payload = {"analysis": analysis}
    headers = _node_headers(user_id)
    # Debug info
    print("🔍 DEBUG save-analysis: Calling Node API")
    print(f"   URL: {url}")
    print(f"   Headers: {headers}")
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        print(f"   Response status: {response.status_code}")
        if response.status_code != 200:
            print(f"   Response text: {response.text}")
        response.raise_for_status()
        return response.json()
    except Exception as e:
        print(f"❌ save-analysis request failed: {e}")
        raise

def node_send_email(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Forward email sending to Node API (stores send log in Mongo).
    Requires payload to include user_id.
    """
    user_id = payload.get("user_id")
    url = f"{NODE_API_BASE}/api/analyze/send-email"
    headers = _node_headers(user_id)
    body = {
        "recipient_email": payload.get("recipient_email"),
        "subject": payload.get("subject"),
        "body": payload.get("body"),
        "html_body": payload.get("html_body"),
        # optional provider override: "nodemailer" | "composio"
        "provider": payload.get("provider"),
    }
    
    # Debug info
    print(f"🔍 DEBUG: Calling Node API")
    print(f"   URL: {url}")
    print(f"   Headers: {headers}")
    print(f"   Body: {body}")
    print(f"   NODE_API_KEY set: {bool(NODE_API_KEY)}")
    print(f"   user_id: {user_id}")
    
    response = requests.post(url, json=body, headers=headers, timeout=30)
    print(f"   Response status: {response.status_code}")
    if response.status_code != 200:
        print(f"   Response text: {response.text}")
    response.raise_for_status()
    return response.json()

class ComposioSaaSManager:
    """SaaS Application Manager with proper Composio authentication"""
    
    def __init__(self):
        # Use the correct Composio import from documentation
        self.composio = Composio(api_key=API_KEYS["COMPOSIO_API_KEY"])
        # FIXED: Using Gemini Flash 1.5 instead of OpenAI (API invalid)
        # In-memory cache for user writing style fingerprints
        self._writing_style_fingerprint_cache: Dict[str, Dict[str, Any]] = {}
        self._style_fingerprint_ttl_seconds: int = STYLE_FINGERPRINT_TTL_SECONDS
        # Lazy-initialized embedding model
        self._embedding_model = None

    def _ensure_embedding_model(self):
        """Lazily load the sentence-transformers embedding model."""
        if self._embedding_model is None:
            if SentenceTransformer is None:
                raise RuntimeError("sentence-transformers not installed. Please add it to requirements.")
            print(f"🧠 Loading embedding model: {EMBEDDING_MODEL_NAME} ...")
            self._embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
            print("✅ Embedding model loaded")

    def _chunk_text(self, text: str, source: str, chunk_size: int = CONTEXT_CHUNK_SIZE, overlap: int = CONTEXT_CHUNK_OVERLAP) -> List[Dict[str, Any]]:
        """Chunk long text with overlap; returns list of {text, source, index}."""
        if not text:
            return []
        cleaned = text.strip()
        if not cleaned:
            return []
        chunks: List[Dict[str, Any]] = []
        start = 0
        index = 0
        while start < len(cleaned):
            end = min(start + chunk_size, len(cleaned))
            chunk_text = cleaned[start:end]
            chunks.append({"text": chunk_text, "source": source, "index": index})
            if end >= len(cleaned):
                break
            start = end - overlap
            if start < 0:
                start = 0
            index += 1
        return chunks

    def _embed_texts(self, texts: List[str]) -> np.ndarray:
        """Embed a list of texts to vectors (n, d)."""
        self._ensure_embedding_model()
        embeddings = self._embedding_model.encode(texts, normalize_embeddings=True)
        return np.array(embeddings)

    def _rank_relevant_chunks(self, query: str, chunks: List[Dict[str, Any]], top_k: int = TOP_K_CONTEXT_CHUNKS, max_chars: int = MAX_CONTEXT_CHARS) -> List[Dict[str, Any]]:
        """Rank chunks by cosine similarity to query; return top chunks within char budget."""
        if not chunks:
            return []
        try:
            texts = [c["text"] for c in chunks]
            chunk_vecs = self._embed_texts(texts)
            query_vec = self._embed_texts([query])[0]
            # Cosine with normalized embeddings is dot product
            scores = np.dot(chunk_vecs, query_vec)
            ranked = sorted(zip(chunks, scores), key=lambda x: float(x[1]), reverse=True)
            selected: List[Dict[str, Any]] = []
            total_chars = 0
            for c, s in ranked[: max(top_k, len(ranked))]:
                if total_chars + len(c["text"]) > max_chars:
                    continue
                c_copy = dict(c)
                c_copy["score"] = float(s)
                selected.append(c_copy)
                total_chars += len(c["text"])
                if len(selected) >= top_k:
                    break
            return selected
        except Exception as e:
            print(f"⚠️ Embedding ranking failed ({str(e)}). Falling back to prompt-token overlap scoring.")
            # Fallback strictly based on user prompt tokens (no predefined keywords)
            def tokenize(text: str) -> List[str]:
                return re.findall(r"[a-zA-Z0-9']+", (text or "").lower())

            query_tokens = set(tokenize(query))
            ranked_with_scores: List[Dict[str, Any]] = []
            for chunk in chunks:
                text = chunk.get("text", "")
                tokens = set(tokenize(text))
                # Overlap score normalized by chunk length (rough)
                overlap = len(query_tokens & tokens)
                length_penalty = max(1.0, len(text) / 600.0)
                score = overlap / length_penalty
                c_copy = dict(chunk)
                c_copy["score"] = float(score)
                ranked_with_scores.append(c_copy)

            ranked_with_scores.sort(key=lambda x: x.get("score", 0.0), reverse=True)
            selected: List[Dict[str, Any]] = []
            total_chars = 0
            for c in ranked_with_scores:
                if total_chars + len(c.get("text", "")) > max_chars:
                    continue
                selected.append(c)
                total_chars += len(c.get("text", ""))
                if len(selected) >= top_k:
                    break
            return selected

    def _infer_email_type(self, prompt_text: str) -> str:
        """Heuristic classifier for email type based on prompt keywords."""
        text = (prompt_text or "").lower()
        if any(k in text for k in ["apply", "application", "resume", "cover letter", "job", "position"]):
            return "job_application"
        if any(k in text for k in ["connect", "network", "introduce", "introduction", "reach out"]):
            return "connection"
        if any(k in text for k in ["proposal", "sales", "offer", "pitch", "pricing", "demo"]):
            return "business_proposal"
        if any(k in text for k in ["bug", "issue", "error", "support", "help", "technical", "api", "docs"]):
            return "technical_inquiry"
        return "general"

    def _select_template_for_type(self, email_type: str) -> str:
        """Return a template id/name for the given email type."""
        mapping = {
            "job_application": "template_job_application_minimal",
            "connection": "template_connection_brief",
            "business_proposal": "template_business_value",
            "technical_inquiry": "template_technical_clarity",
            "general": "template_general_crisp",
        }
        return mapping.get(email_type, "template_general_crisp")

    def _create_email_plan(self, prompt_text: str, style_fp: Dict[str, Any], selected_chunks: List[Dict[str, Any]], recipient_email: str, subject: str) -> Dict[str, Any]:
        """Create a lightweight, dynamic plan for the email generation."""
        email_type = self._infer_email_type(prompt_text)
        template_id = self._select_template_for_type(email_type)
        tone = style_fp.get("writing_tone", "Professional")
        approach = style_fp.get("communication_approach", "Direct")
        vocab = style_fp.get("vocabulary_style", "Standard")

        # Pull brief context points from top chunks
        context_points: List[str] = []
        for c in selected_chunks[:5]:
            txt = c.get("text", "").strip()
            if not txt:
                continue
            # Use first sentence or up to 140 chars
            first_period = txt.find(".")
            snippet = txt[: first_period + 1] if 0 <= first_period <= 140 else txt[:140]
            if len(snippet) < len(txt):
                snippet = snippet.rstrip() + ("..." if not snippet.endswith("...") else "")
            context_points.append(f"{c.get('source', 'Context')}: {snippet}")

        plan: Dict[str, Any] = {
            "email_type": email_type,
            "template": template_id,
            "tone": tone,
            "communication_approach": approach,
            "vocabulary": vocab,
            "target_length_words": "50-150",
            "structure": {
                "greeting_style": style_fp.get("greeting_preferences", "Professional, warm"),
                "opening_goal": "Establish purpose and relevance in 1-2 sentences",
                "body_points": context_points[:3],
                "closing_goal": "Reiterate value and suggest next step",
                "cta_style": "Clear, low-friction call to action",
                "signature_style": style_fp.get("closing_preferences", "Professional sign-off")
            },
            "selected_context_sources": [c.get("source", "Context") for c in selected_chunks[:8]],
            "subject_hint": subject or "[Generate professional subject]",
            "recipient_email": recipient_email,
        }
        return plan
    
    def _extract_accounts_from_response(self, response) -> List:
        """Safely extract accounts list from Composio response object"""
        try:
            # Try different ways to access the accounts list
            if hasattr(response, 'items') and response.items:
                return list(response.items)
            elif hasattr(response, 'data') and response.data:
                return list(response.data)
            elif hasattr(response, 'accounts') and response.accounts:
                return list(response.accounts)
            elif isinstance(response, list):
                return response
            else:
                # Debug: Print response structure for troubleshooting
                return []
        except Exception as e:
            print(f"⚠️ Error extracting accounts: {str(e)}")
            return []
    
    def _safe_get_connection_attr(self, connection, attr_name: str, default: str = 'unknown'):
        """Safely get attribute from connection object with multiple fallbacks"""
        if attr_name == 'app_name':
            # Try direct string attributes first
            app_name = (getattr(connection, 'app_name', None) or 
                       getattr(connection, 'appName', None) or
                       getattr(connection, 'app', None))
            
            if app_name and isinstance(app_name, str):
                return app_name
            
            # FIXED: Handle toolkit objects - extract string attributes
            toolkit = getattr(connection, 'toolkit', None)
            if toolkit:
                # Try different string attributes from toolkit object
                toolkit_name = (getattr(toolkit, 'slug', None) or
                               getattr(toolkit, 'name', None) or
                               getattr(toolkit, 'app_name', None) or
                               getattr(toolkit, 'appName', None) or
                               getattr(toolkit, 'app', None))
                
                if toolkit_name and isinstance(toolkit_name, str):
                    return toolkit_name
                elif toolkit_name:
                    pass
                
                # Last resort: try string conversion
                try:
                    if hasattr(toolkit, '__str__'):
                        toolkit_str = str(toolkit)
                        if toolkit_str and toolkit_str != str(type(toolkit)):
                            return toolkit_str
                except:
                    pass
                    
            # Try integration object
            integration = getattr(connection, 'integration', None)
            if integration:
                integration_name = (getattr(integration, 'slug', None) or
                                  getattr(integration, 'name', None) or
                                  getattr(integration, 'app_name', None) or
                                  str(integration) if hasattr(integration, '__str__') else None)
                if integration_name and isinstance(integration_name, str):
                    return integration_name
            
            return default
            
        elif attr_name == 'user_id':
            return (getattr(connection, 'user_id', None) or 
                   getattr(connection, 'userId', None) or
                   getattr(connection, 'entity_id', None) or
                   default)
        else:
            return getattr(connection, attr_name, default)
    
    def create_user_connection(self, user_id: str, app_name: str) -> Dict:
        """Create connection request for user and app"""
        try:
            # Get auth config ID for the app
            auth_config_id = CONFIG["AUTH_CONFIG_IDS"].get(app_name.lower())
            
            if not auth_config_id:
                # ADDITIONAL DEBUG: Try to verify with Composio API
                try:
                    # Test the auth config ID directly if provided
                    provided_id = CONFIG['AUTH_CONFIG_IDS'].get(app_name.lower())
                    if provided_id:
                        # Try using the provided ID even though the check failed
                        auth_config_id = provided_id
                except Exception as debug_error:
                    pass
            
            # Final check - if still no auth_config_id after debug attempts
            if not auth_config_id:
                return {
                    "success": False,
                    "error": f"Auth config not found for {app_name}. Please create one at https://app.composio.dev/apps",
                    "app_name": app_name,
                    "user_id": user_id,
                    "debug_info": f"Searched for '{app_name.lower()}' in config, available: {list(CONFIG['AUTH_CONFIG_IDS'].keys())}",
                    "setup_instructions": {
                        "step1": "Visit https://app.composio.dev/apps",
                        "step2": f"Click 'Setup Integration' for {app_name.title()}",
                        "step3": "Choose OAuth2 scheme and configure scopes",
                        "step4": "Copy the auth config ID (starts with 'ac_')",
                        "step5": f"Update your code: CONFIG['AUTH_CONFIG_IDS']['{app_name.lower()}'] = 'your_auth_config_id'",
                        "step6": "RESTART the Python server to reload config!"
                    }
                }
            
            # Create connection request using correct Composio API from docs
            connection_request = self.composio.connected_accounts.initiate(
                user_id=user_id,
                auth_config_id=auth_config_id
            )
            
            return {
                "success": True,
                "redirect_url": connection_request.redirect_url,
                "connection_id": connection_request.id,
                "app_name": app_name,
                "user_id": user_id,
                "status": "pending"
            }
            
        except Exception as error:
            error_msg = str(error)
            
            # Provide specific help for auth config errors
            if "Auth config not found" in error_msg:
                return {
                    "success": False,
                    "error": f"Auth config not found for {app_name}",
                    "app_name": app_name,
                    "user_id": user_id,
                    "help": {
                        "message": "You need to create an auth config first",
                        "instructions": [
                            "1. Visit https://app.composio.dev/apps",
                            f"2. Find and click on {app_name.title()}",
                            "3. Click 'Setup Integration'",
                            "4. Choose OAuth2 and configure your app credentials",
                            "5. Copy the auth config ID (starts with 'ac_')",
                            f"6. Update your code: CONFIG['AUTH_CONFIG_IDS']['{app_name.lower()}'] = 'your_auth_config_id'"
                        ]
                    }
                }
            
            return {
                "success": False,
                "error": error_msg,
                "app_name": app_name,
                "user_id": user_id
            }
    
    def check_connection_status(self, user_id: str, app_name: str) -> Dict:
        """Check if user has active connection for app"""
        try:
            # FIXED: Remove user_id parameter - not supported by Composio SDK
            # Error was: "ConnectedAccountsResource.list() got an unexpected keyword argument 'user_id'"
            response = self.composio.connected_accounts.list()
            
            # FIXED: Safely extract accounts list from response object
            # Error was: "object of type 'ConnectedAccountListResponse' has no len()"
            connected_accounts = self._extract_accounts_from_response(response)
            
            # Filter connections by user_id (since API doesn't support user_id parameter)
            user_connections = []
            for conn in connected_accounts:
                # Check if connection belongs to this user
                conn_user = getattr(conn, 'user_id', None) or getattr(conn, 'userId', None) or getattr(conn, 'entity_id', None)
                if conn_user == user_id or not conn_user:  # Include if user matches or no user info
                    user_connections.append(conn)
            
            # More flexible app name matching with safe attribute access
            app_connections = []
            for conn in user_connections:
                conn_app = self._safe_get_connection_attr(conn, 'app_name', '')
                
                # FIXED: Ensure both values are strings before calling .lower()
                if conn_app and isinstance(conn_app, str) and isinstance(app_name, str):
                    try:
                        # Try multiple matching strategies
                        if (app_name.lower() == conn_app.lower() or 
                            app_name.lower() in conn_app.lower() or
                            conn_app.lower() in app_name.lower()):
                            app_connections.append(conn)
                    except AttributeError as e:
                        # Try simple string conversion as fallback
                        try:
                            if str(conn_app).lower() == str(app_name).lower():
                                app_connections.append(conn)
                        except:
                            pass
            
            if app_connections:
                connection = app_connections[0]
                
                # FIXED: Use helper method for safe attribute access
                conn_status = self._safe_get_connection_attr(connection, 'status', 'unknown')
                conn_id = self._safe_get_connection_attr(connection, 'id', 'unknown')
                conn_app = self._safe_get_connection_attr(connection, 'app_name', 'unknown')
                
                # FIXED: Check if connection is truly active with safe string handling
                try:
                    if isinstance(conn_status, str):
                        is_active = conn_status.lower() in ['active', 'connected', 'success']
                    else:
                        # Handle non-string status objects
                        status_str = str(conn_status).lower() if conn_status else 'unknown'
                        is_active = status_str in ['active', 'connected', 'success']
                except AttributeError as e:
                    is_active = False
                
                return {
                    "connected": is_active,
                    "status": conn_status,
                    "app_name": app_name,
                    "connection_id": conn_id,
                    "created_at": self._safe_get_connection_attr(connection, 'created_at', 'Unknown'),
                    "updated_at": self._safe_get_connection_attr(connection, 'updated_at', 'Unknown'),
                    "raw_app_name": conn_app,
                    "debug_info": f"Found as: {conn_app}, Status: {conn_status}"
                }
            else:
                # FIXED: Use helper method for safe app name access
                available_apps = [self._safe_get_connection_attr(conn, 'app_name', 'unknown') 
                                for conn in user_connections]
                return {
                    "connected": False,
                    "status": "not_connected",
                    "app_name": app_name,
                    "debug_info": f"Available for {user_id}: {available_apps}"
                }
                
        except Exception as error:
            error_msg = str(error)
            print(f"❌ Error checking connection status: {error_msg}")
            
            # Check for specific API errors and provide helpful messages
            if "unexpected keyword argument 'user_id'" in error_msg:
                print("💡 Note: user_id parameter removed from list() call")
                error_msg = "API parameter issue (fixed in this version)"
            elif "has no len()" in error_msg:
                print("💡 Note: Using .items to access ConnectedAccountListResponse")
                error_msg = "Response structure issue (fixed in this version)"
            elif "has no attribute 'app_name'" in error_msg:
                print("💡 Note: Using safe attribute access for connection objects")
                error_msg = "Connection object attribute issue (fixed in this version)"
            elif "'lower'" in error_msg and "object" in error_msg:
                print("💡 Note: Calling .lower() on object instead of string - using string extraction")
                error_msg = "Object string method issue (fixed in this version)"
            elif "AttributeError" in error_msg and ("toolkit" in error_msg.lower() or "ItemToolkit" in error_msg):
                print("💡 Note: Toolkit object attribute access - using safe string extraction")
                error_msg = "Toolkit object handling issue (fixed in this version)"
            elif "ConnectedAccountListResponse" in error_msg:
                print("💡 API response structure issue detected")
            elif "ConnectedAccountsResource" in error_msg:
                print("💡 API method issue detected")
            
            import traceback
            traceback.print_exc()
            return {
                "connected": False,
                "status": "error",
                "error": error_msg,
                "app_name": app_name,
                "fix_applied": "user_id parameter removed from API call"
            }
    
    def get_user_connections_overview(self, user_id: str) -> Dict:
        """Get overview of all user connections"""
        try:
            connections_status = {}
            
            for app_name in CONFIG["SUPPORTED_APPS"]:
                status = self.check_connection_status(user_id, app_name)
                connections_status[app_name] = status
            
            # Count connected apps
            connected_count = sum(1 for status in connections_status.values() if status.get("connected", False))
            
            return {
                "user_id": user_id,
                "total_apps": len(CONFIG["SUPPORTED_APPS"]),
                "connected_apps": connected_count,
                "connections": connections_status,
                "last_checked": datetime.now().isoformat()
            }
            
        except Exception as error:
            return {
                "user_id": user_id,
                "error": str(error),
                "connections": {}
            }
    
    def wait_for_connection_async(self, user_id: str, app_name: str, timeout: int = 300) -> Dict:
        """Wait for connection to become active (with timeout)"""
        try:
            start_time = time.time()
            
            while time.time() - start_time < timeout:
                status = self.check_connection_status(user_id, app_name)
                
                if status.get("connected") and status.get("status") == "active":
                    return {
                        "success": True,
                        "message": f"{app_name} connection established",
                        "status": status
                    }
                
                time.sleep(5)  # Check every 5 seconds
            
            # Timeout reached
            return {
                "success": False,
                "message": f"Timeout waiting for {app_name} connection",
                "timeout": True
            }
            
        except Exception as error:
            return {
                "success": False,
                "error": str(error)
            }
    
    def get_authenticated_tools(self, user_id: str, app_names: List[str]) -> Dict:
        """Get authenticated tools for user and apps using docs API"""
        try:
            print(f"🛠️ Getting authenticated tools for {user_id}...")
            
            # Check connections first
            connected_toolkits = []
            for app_name in app_names:
                status = self.check_connection_status(user_id, app_name)
                if status.get("connected"):
                    # FIXED: Ensure app_name is string before calling .upper()
                    if isinstance(app_name, str):
                        connected_toolkits.append(app_name.upper())
                    else:
                        toolkit_str = str(app_name).upper() if app_name else 'UNKNOWN'
                        connected_toolkits.append(toolkit_str)
            
            if not connected_toolkits:
                return {
                    "success": False,
                    "message": "No connected apps found",
                    "tools": []
                }
            
            # Get tools using the correct API from docs
            tools = self.composio.tools.get(
                user_id=user_id,
                toolkits=connected_toolkits,
                limit=1000  # Increased limit to see more tools
            )
            

            
            return {
                "success": True,
                "tools": tools,
                "connected_apps": connected_toolkits,
                "tool_count": len(tools)
            }
            
        except Exception as error:
            return {
                "success": False,
                "error": str(error),
                "tools": []
            }

    def list_available_tools(self, user_id: str) -> Dict:
        """List all available tools for debugging"""
        try:
            # Get tools for all supported apps
            tools_result = self.get_authenticated_tools(user_id, CONFIG["SUPPORTED_APPS"])
            
            if not tools_result["success"]:
                return {
                    "success": False,
                    "error": "No tools available",
                    "tools": []
                }
            
            # Extract tool names
            tool_names = []
            for tool in tools_result["tools"]:
                if hasattr(tool, 'function') and hasattr(tool.function, 'name'):
                    tool_names.append(tool.function.name)
                elif hasattr(tool, 'name'):
                    tool_names.append(tool.name)
                else:
                    tool_names.append(str(tool))
            
            # Group by app (Gmail tools removed)
            notion_tools = [name for name in tool_names if 'NOTION' in name.upper()]
            
            return {
                "success": True,
                "all_tools": tool_names,
                "notion_tools": notion_tools,
                "total_count": len(tool_names)
            }
            
        except Exception as error:
            return {
                "success": False,
                "error": str(error),
                "tools": []
            }


    

    
    def execute_tool_action(self, user_id: str, tool_name: str, parameters: Dict) -> Dict:
        """Execute tool action for authenticated user using Gemini Flash 1.5"""
        try:
            # Get authenticated tools
            tools_result = self.get_authenticated_tools(user_id, CONFIG["SUPPORTED_APPS"])
            
            if not tools_result["success"]:
                return {
                    "success": False,
                    "message": "No authenticated tools available"
                }
            
            # Prepare enhanced prompt for Gemini (Gmail-specific analysis removed)
            prompt = f"""
🔧 COMPOSIO TOOL EXECUTION ANALYSIS

Tool Name: {tool_name}
Parameters: {json.dumps(parameters, indent=2)}
User ID: {user_id}

Connected Apps: {tools_result.get('connected_apps', [])}
Available Tools: {tools_result.get('tool_count', 0)}

ANALYZE THIS REQUEST:

1. **Tool Function**: What will this tool do specifically?
2. **Parameter Processing**: How will the parameters be handled?
3. **Expected Action**: What is the expected outcome?
4. **Validation**: Check required fields and format
5. **Success Criteria**: What indicates successful execution?
6. **Potential Issues**: Authentication, permissions, API limits

Provide detailed analysis with actionable insights.
"""
            
            # Use Gemini Flash 1.5 for processing
            model = genai.GenerativeModel('gemini-1.5-flash')
            response = model.generate_content(prompt)
            
            # Execute actual tool using CORRECT Composio SDK method
            actual_result = None
            try:
                if tools_result["tools"] and len(tools_result["tools"]) > 0:
                   
                    # Gmail parameter mapping removed - using parameters as-is
                    
                    # Get correct tool slug (Gmail mapping removed)
                    tool_slug = tool_name.upper()
                    
                    # Use parameters as-is (Gmail mapping removed)
                    mapped_parameters = parameters
                    
                    # CORRECT METHOD: composio.tools.execute() with 'slug' parameter
                    actual_result = self.composio.tools.execute(
                        slug=tool_slug,  # FIXED: Use 'slug' not 'tool_slug'
                        user_id=user_id,
                        arguments=mapped_parameters  # Use mapped parameters
                    )
                    
                    # Add execution metadata
                    if isinstance(actual_result, dict):
                        actual_result["tool_slug"] = tool_slug
                        actual_result["execution_method"] = "composio.tools.execute"
                        actual_result["sdk_method"] = "slug + arguments + user_id"
                        actual_result["parameter_mapping"] = {
                            "original": parameters,
                            "mapped": mapped_parameters,
                            "mapping_applied": True
                        }
                    
                else:
                    actual_result = {
                        "status": "no_tools", 
                        "message": "No authenticated tools available",
                        "available_tools": tools_result.get('tool_count', 0)
                    }
                    
            except Exception as tool_error:
                actual_result = {
                    "status": "error",
                    "message": f"Tool execution failed: {str(tool_error)}",
                    "tool_attempted": tool_name,
                    "fix_applied": "Using correct composio.tools.execute(slug=..., user_id=..., arguments=...)",
                    "correct_method": "composio.tools.execute(slug='TOOL_NAME', user_id='user', arguments={...})",
                    "note": "Parameter names: slug (not tool_slug), arguments (not params), user_id"
                }
            
            return {
                "success": True,
                "result": {
                    "message": f"Tool {tool_name} processed using Gemini Flash 1.5",
                    "parameters": parameters,
                    "gemini_analysis": response.text if response else "No Gemini response",
                    "actual_execution": actual_result,
                    "ai_model": "gemini-1.5-flash",
                    "connected_apps": tools_result.get('connected_apps', []),
                    "tools_available": tools_result.get('tool_count', 0)
                },
                "tool_name": tool_name,
                "parameters": parameters,
                "execution_method": "gemini_flash_1.5"
            }
            
        except Exception as error:
            print(f"❌ Error executing tool {tool_name} with Gemini: {str(error)}")
            return {
                "success": False,
                "error": str(error),
                "tool_name": tool_name,
                "ai_model": "gemini-1.5-flash",
                "note": "OpenAI API was invalid, using Gemini Flash 1.5 as fallback"
            }



    def fetch_user_data_from_notion(self, user_id: str) -> Dict:
        """Fetch user information from Notion for personalization"""
        try:
            print(f"📝 Fetching Notion data for user {user_id}...")
            
            # Check if Notion is connected
            notion_status = self.check_connection_status(user_id, "notion")
            if not notion_status.get("connected"):
                return {
                    "success": False,
                    "error": "Notion not connected",
                    "data": {}
                }
            
            # Get Notion tools - but don't fail if tools not available
            tools_result = self.get_authenticated_tools(user_id, ["notion"])
            if not tools_result["success"]:
                print(f"⚠️ No Notion tools available, but continuing with basic data fetch")
                # Don't return error, continue with basic data fetch
            
            notion_data = {}
            
            # Fetch user info - try different possible tool names
            try:
                # Try the correct tool name based on your available tools
                user_result = self.composio.tools.execute(
                    slug="NOTION_GET_ABOUT_ME",  # Using your actual tool name
                    user_id=user_id,
                    arguments={}
                )
                notion_data["user"] = user_result if user_result else {}
                print(f"✅ Notion user data fetched")
            except Exception as e:
                print(f"⚠️ Failed to fetch Notion user with NOTION_GET_ABOUT_ME: {str(e)}")
                try:
                    # Fallback to alternative tool name with valid block ID
                    user_result = self.composio.tools.execute(
                        slug="NOTION_FETCH_BLOCK_CONTENTS",  # Using available tool
                        user_id=user_id,
                        arguments={
                            "block_id": "00000000-0000-0000-0000-000000000000"  # Valid UUID format
                        }
                    )
                    notion_data["user"] = user_result if user_result else {}
                    print(f"✅ Notion user data fetched (fallback)")
                except Exception as e2:
                    print(f"⚠️ Failed to fetch Notion user with fallback: {str(e2)}")
                    notion_data["user"] = {"error": f"Both attempts failed: {str(e)}, {str(e2)}"}
            
            # Fetch pages using multiple strategies
            try:
                # Strategy 1: Search with empty query to get all pages
                print(f"🔍 Trying Notion search strategy 1: Empty query")
                pages_result = self.composio.tools.execute(
                    slug="NOTION_SEARCH_NOTION_PAGE",
                    user_id=user_id,
                    arguments={
                        "query": "",  # Empty query to get all pages
                        "page_size": 20
                    }
                )
                notion_data["pages"] = pages_result if pages_result else {}
                
                # Check if we got results
                results_count = 0
                if pages_result and isinstance(pages_result, dict):
                    results_data = pages_result.get('data', {}).get('response_data', {}).get('results', [])
                    results_count = len(results_data) if isinstance(results_data, list) else 0
                
                print(f"✅ Notion pages search completed - Found {results_count} pages")
                
                # Strategy 2: If no results, try different search terms
                if results_count == 0:
                    print(f"🔍 Trying Notion search strategy 2: Common search terms")
                    search_terms = ["", "page", "document", "note", "task", "project"]
                    
                    for term in search_terms:
                        try:
                            print(f"   🔍 Searching for: '{term}'")
                            search_result = self.composio.tools.execute(
                                slug="NOTION_SEARCH_NOTION_PAGE",
                                user_id=user_id,
                                arguments={
                                    "query": term,
                                    "page_size": 20
                                }
                            )
                            
                            if search_result and isinstance(search_result, dict):
                                search_results_data = search_result.get('data', {}).get('response_data', {}).get('results', [])
                                search_results_count = len(search_results_data) if isinstance(search_results_data, list) else 0
                                
                                if search_results_count > 0:
                                    print(f"   ✅ Found {search_results_count} pages with term '{term}'")
                                    notion_data["pages"] = search_result
                                    break
                                else:
                                    print(f"   ❌ No results for term '{term}'")
                        except Exception as search_error:
                            print(f"   ⚠️ Search failed for term '{term}': {str(search_error)}")
                            continue
                
            except Exception as e:
                print(f"⚠️ Failed to fetch Notion pages: {str(e)}")
                notion_data["pages"] = {"error": str(e), "note": "Using available tools: NOTION_SEARCH_NOTION_PAGE"}
            
            # Try alternative Notion tools for more content
            try:
                # Try different Notion tools to get user workspace info
                print(f"🔍 Trying alternative Notion tools...")
                
                # Tool 1: Try to get user's Notion workspace info
                try:
                    workspace_result = self.composio.tools.execute(
                        slug="NOTION_GET_ABOUT_ME",
                        user_id=user_id,
                        arguments={}
                    )
                    if workspace_result:
                        notion_data["workspace"] = workspace_result
                        print(f"✅ Notion workspace info fetched")
                except Exception as ws_error:
                    print(f"⚠️ Workspace info failed: {str(ws_error)}")
                
                # Tool 2: Try to fetch databases/blocks
                databases_found = False
                
                # First try to use any page ID we found from search
                block_id = None
                if notion_data.get("pages") and isinstance(notion_data["pages"], dict):
                    results = notion_data["pages"].get('data', {}).get('response_data', {}).get('results', [])
                    if results and len(results) > 0:
                        first_result = results[0]
                        block_id = first_result.get('id')
                        print(f"✅ Found block ID from pages: {block_id}")
                
                if block_id:
                    try:
                        databases_result = self.composio.tools.execute(
                            slug="NOTION_FETCH_NOTION_BLOCK",
                            user_id=user_id,
                            arguments={
                                "block_id": block_id
                            }
                        )
                        notion_data["databases"] = databases_result if databases_result else {}
                        databases_found = True
                        print(f"✅ Notion block fetched using page ID: {block_id}")
                    except Exception as db_error:
                        print(f"⚠️ Block fetch failed with page ID: {str(db_error)}")
                
                # If no databases found, try other tools
                if not databases_found:
                    try:
                        # Try fetching block contents (might give us more content)
                        child_blocks_result = self.composio.tools.execute(
                            slug="NOTION_FETCH_BLOCK_CONTENTS",
                            user_id=user_id,
                            arguments={
                                "block_id": block_id or "00000000-0000-0000-0000-000000000000"
                            }
                        )
                        notion_data["child_blocks"] = child_blocks_result if child_blocks_result else {}
                        print(f"✅ Notion block contents fetched")
                    except Exception as child_error:
                        print(f"⚠️ Block contents fetch failed: {str(child_error)}")
                        notion_data["databases"] = {"error": str(child_error), "note": "No valid block IDs found"}
                    
            except Exception as e:
                print(f"⚠️ Failed to fetch Notion additional data: {str(e)}")
                notion_data["databases"] = {"error": str(e), "note": "Alternative tools failed"}
            
            # ENHANCED: Fetch detailed content for pages found (TWO-STEP PROCESS)
            # STEP 1: We already have page IDs from search results (database rows)
            # STEP 2: Now fetch actual text content using NOTION_FETCH_BLOCK_CONTENTS
            # This is required because database rows only contain properties, not the full text content
            detailed_pages_content = []
            if notion_data.get("pages") and isinstance(notion_data["pages"], dict):
                results = notion_data["pages"].get('data', {}).get('response_data', {}).get('results', [])
                if results and isinstance(results, list):
                    print(f"📋 STEP 1: Found {len(results)} Notion pages/database rows")
                    print(f"📋 STEP 2: Fetching detailed content for {min(len(results), 5)} pages...")
                    
                    for i, page in enumerate(results[:5]):  # First 5 pages
                        try:
                            page_id = page.get("id")
                            page_title = extract_notion_page_title(page)
                            
                            if page_id:
                                print(f"🔍 Processing page {i+1}: {page_title} (ID: {page_id})")
                                
                                # STEP 2: Use NOTION_FETCH_BLOCK_CONTENTS to get actual text content
                                print(f"   🔄 Calling NOTION_FETCH_BLOCK_CONTENTS for page ID: {page_id}")
                                content_result = fetch_notion_page_content(self.composio, user_id, page_id)
                                
                                detailed_pages_content.append({
                                    "title": page_title,
                                    "id": page_id,
                                    "url": page.get("url", ""),
                                    "content": content_result["content"],
                                    "blocks_count": content_result["blocks_count"],
                                    "content_type": content_result.get("content_type", "unknown"),
                                    "success": content_result["success"]
                                })
                                
                                if content_result["success"]:
                                    print(f"✅ Content fetched: {len(content_result['content'])} chars, {content_result['blocks_count']} blocks")
                                    print(f"   Content type: {content_result.get('content_type', 'unknown')}")
                                    print(f"   Content preview: {content_result['content'][:100]}...")
                                    if len(content_result['content']) > 100:
                                        print(f"   FULL CONTENT: {content_result['content']}")
                                    else:
                                        print(f"   FULL CONTENT: {content_result['content']}")
                                else:
                                    print(f"⚠️ Content fetch failed: {content_result['content']}")
                            else:
                                print(f"⚠️ No page ID found for page {i+1}")
                                
                        except Exception as page_error:
                            print(f"⚠️ Error processing page {i+1}: {str(page_error)}")
                            continue
            
            # Add detailed content to notion_data
            notion_data["detailed_pages_content"] = detailed_pages_content
            
            # DEBUG: Print actual Notion data structure
            print(f"🔍 DEBUG: Notion data structure:")
            print(f"   Pages result type: {type(notion_data.get('pages'))}")
            if notion_data.get("pages") and isinstance(notion_data["pages"], dict):
                results = notion_data["pages"].get('data', {}).get('response_data', {}).get('results', [])
                print(f"   Pages results count: {len(results) if isinstance(results, list) else 'Not a list'}")
                if results and len(results) > 0:
                    print(f"   First page keys: {list(results[0].keys()) if isinstance(results[0], dict) else 'Not a dict'}")
                else:
                    print(f"   No pages found - workspace might be empty")
            
            print(f"   Other data available: {list(notion_data.keys())}")
            print(f"   Detailed content pages: {len(detailed_pages_content)}")
            
            return {
                "success": True,
                "data": notion_data,
                "source": "notion",
                "timestamp": datetime.now().isoformat()
            }
            
        except Exception as error:
            print(f"❌ Error fetching Notion data: {str(error)}")
            return {
                "success": False,
                "error": str(error),
                "data": {}
            }



    def extract_text_from_pdf(self, pdf_file_data: str) -> Dict:
        """Extract text content from PDF file data (base64 encoded)"""
        try:
            print(f"📄 Extracting text from PDF...")
            
            # Decode base64 PDF data
            try:
                pdf_bytes = base64.b64decode(pdf_file_data)
                print(f"✅ PDF data decoded successfully ({len(pdf_bytes)} bytes)")
            except Exception as decode_error:
                print(f"❌ Error decoding PDF data: {str(decode_error)}")
                return {
                    "success": False,
                    "error": f"Invalid PDF data format: {str(decode_error)}",
                    "extracted_text": "",
                    "word_count": 0,
                    "page_count": 0
                }
            
            # Create PDF reader object
            try:
                pdf_reader = PyPDF2.PdfReader(io.BytesIO(pdf_bytes))
                page_count = len(pdf_reader.pages)
                print(f"📄 PDF has {page_count} pages")
            except Exception as pdf_error:
                print(f"❌ Error reading PDF: {str(pdf_error)}")
                return {
                    "success": False,
                    "error": f"Could not read PDF file: {str(pdf_error)}",
                    "extracted_text": "",
                    "word_count": 0,
                    "page_count": 0
                }
            
            # Extract text from all pages
            extracted_text = ""
            for page_num, page in enumerate(pdf_reader.pages):
                try:
                    page_text = page.extract_text()
                    if page_text:
                        extracted_text += f"\n\n--- Page {page_num + 1} ---\n{page_text}"
                        print(f"✅ Extracted text from page {page_num + 1}")
                    else:
                        print(f"⚠️ No text found on page {page_num + 1}")
                except Exception as page_error:
                    print(f"⚠️ Error extracting text from page {page_num + 1}: {str(page_error)}")
                    continue
            
            # Clean up extracted text
            extracted_text = extracted_text.strip()
            word_count = len(extracted_text.split()) if extracted_text else 0
            
            print(f"✅ PDF text extraction completed!")
            print(f"📏 Total text length: {len(extracted_text)} characters")
            print(f"📊 Word count: {word_count} words")
            print(f"📄 Pages processed: {page_count}")
            
            return {
                "success": True,
                "extracted_text": extracted_text,
                "word_count": word_count,
                "page_count": page_count,
                "text_preview": extracted_text[:500] + "..." if len(extracted_text) > 500 else extracted_text
            }
            
        except Exception as error:
            print(f"❌ Error extracting PDF text: {str(error)}")
            return {
                "success": False,
                "error": str(error),
                "extracted_text": "",
                "word_count": 0,
                "page_count": 0
            }

    def analyze_pdf_content_with_gemini(self, pdf_text: str) -> Dict:
        """Analyze PDF content using Gemini AI"""
        try:
            print(f"🧠 Analyzing PDF content with Gemini...")
            
            if not pdf_text or len(pdf_text.strip()) < 10:
                return {
                    "success": False,
                    "error": "PDF text too short for analysis",
                    "analysis": {}
                }
            
            # Create Gemini prompt for PDF analysis
            analysis_prompt = f"""
📄 PDF CONTENT ANALYSIS

Analyze the following PDF content and provide comprehensive insights:

PDF CONTENT:
{pdf_text[:8000] if len(pdf_text) > 8000 else pdf_text}

ANALYSIS TASK:
Provide detailed analysis of this PDF content including:

1. **CONTENT TYPE & PURPOSE:**
   - What type of document is this? (resume, report, article, etc.)
   - What is the main purpose of this document?
   - Who is the target audience?

2. **KEY INFORMATION EXTRACTION:**
   - What are the main topics or themes?
   - What key facts, data, or insights are presented?
   - Are there any important dates, names, or references?

3. **WRITING STYLE & TONE:**
   - How formal or informal is the writing?
   - What is the overall tone? (professional, academic, casual, etc.)
   - What vocabulary level is used?

4. **STRUCTURE & ORGANIZATION:**
   - How is the content organized?
   - Are there clear sections or headings?
   - Is the information well-structured?

5. **TECHNICAL DETAILS:**
   - Are there any technical terms or jargon?
   - What field or industry does this relate to?
   - Any specific methodologies or frameworks mentioned?

6. **PERSONAL INSIGHTS:**
   - What does this content reveal about the author?
   - What are their expertise areas?
   - What is their communication style?

OUTPUT FORMAT (JSON):
{{
    "content_type": "Type of document",
    "main_purpose": "Primary purpose of the document",
    "target_audience": "Intended audience",
    "key_topics": ["topic1", "topic2", "topic3"],
    "main_insights": ["insight1", "insight2", "insight3"],
    "writing_style": "Description of writing style",
    "tone": "Formal/Informal/Technical/etc",
    "vocabulary_level": "Basic/Intermediate/Advanced",
    "structure_quality": "Well-organized/Somewhat organized/Poorly organized",
    "technical_complexity": "Low/Medium/High",
    "author_expertise": ["expertise1", "expertise2"],
    "communication_style": "Description of communication approach",
    "confidence_level": "High/Medium/Low based on content clarity"
}}

Provide detailed, specific analysis based on the actual content.
"""
            
            # Use Gemini for analysis
            print("🧠 Sending PDF content to Gemini for analysis...")
            model = genai.GenerativeModel('gemini-1.5-flash')
            response = model.generate_content(analysis_prompt)
            
            print("✅ Gemini PDF analysis completed!")
            
            # Parse Gemini response
            try:
                response_text = response.text
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                
                if json_match:
                    analysis_result = json.loads(json_match.group())
                    return {
                        "success": True,
                        "analysis": analysis_result,
                        "raw_response": response_text
                    }
                else:
                    print(f"⚠️ Could not extract JSON from Gemini response")
                    return {
                        "success": False,
                        "error": "Could not parse Gemini analysis response",
                        "raw_response": response_text,
                        "analysis": {}
                    }
                    
            except json.JSONDecodeError as json_error:
                print(f"❌ Error parsing Gemini JSON response: {str(json_error)}")
                return {
                    "success": False,
                    "error": f"Invalid JSON response from Gemini: {str(json_error)}",
                    "raw_response": response_text,
                    "analysis": {}
                }
                
        except Exception as error:
            print(f"❌ Error analyzing PDF with Gemini: {str(error)}")
            return {
                "success": False,
                "error": str(error),
                "analysis": {}
            }

    def get_writing_style_fingerprint(self, user_id: str, user_data: Dict, pdf_content: str = "", force_refresh: bool = False) -> Dict:
        """Return a compact, cached writing style fingerprint for a user.

        The fingerprint is a compact JSON summarizing tone, vocabulary, communication style,
        and email preferences. Cached for TTL; regenerated on expiry or when forced.
        """
        try:
            now_ts = int(time.time())
            cached_entry = self._writing_style_fingerprint_cache.get(user_id)

            if not force_refresh and cached_entry and cached_entry.get("expires_at_ts", 0) > now_ts:
                print(f"♻️ Using cached writing style fingerprint for user {user_id} (expires at {cached_entry.get('expires_at')})")
                return cached_entry["fingerprint"]

            print(f"🔄 Generating writing style fingerprint for user {user_id} (force_refresh={force_refresh})...")
            # Reuse the existing analysis to derive a compact fingerprint
            analysis = self.analyze_user_writing_style(user_data, pdf_content)

            created_at_iso = datetime.now().isoformat()
            expires_at_ts = now_ts + self._style_fingerprint_ttl_seconds
            expires_at_iso = datetime.fromtimestamp(expires_at_ts).isoformat()

            # Build compact fingerprint (no raw content stored)
            fingerprint: Dict[str, Any] = {
                "writing_tone": analysis.get("writing_tone") or analysis.get("tone") or "Professional",
                "vocabulary_style": analysis.get("vocabulary_style") or analysis.get("vocabulary_level") or "Standard",
                "communication_approach": analysis.get("communication_approach") or analysis.get("communication_style") or "Direct",
                "email_style_recommendations": analysis.get("email_style_recommendations", ""),
                "greeting_preferences": analysis.get("greeting_preferences", ""),
                "closing_preferences": analysis.get("closing_preferences", ""),
                "sample_phrases": (analysis.get("sample_phrases") or [])[:8],
                "technical_communication": analysis.get("technical_communication", ""),
                "created_at": created_at_iso,
                "expires_at": expires_at_iso,
                "ttl_seconds": self._style_fingerprint_ttl_seconds,
                "fingerprint_version": 1
            }

            # Cache it
            self._writing_style_fingerprint_cache[user_id] = {
                "fingerprint": fingerprint,
                "created_at": created_at_iso,
                "expires_at": expires_at_iso,
                "expires_at_ts": expires_at_ts
            }

            print(f"✅ Cached writing style fingerprint for user {user_id} (TTL={self._style_fingerprint_ttl_seconds}s)")
            return fingerprint
        except Exception as cache_error:
            print(f"⚠️ Failed to get or cache writing style fingerprint: {str(cache_error)}. Falling back to live analysis.")
            return self.analyze_user_writing_style(user_data, pdf_content)

    def analyze_user_writing_style(self, user_data: Dict, pdf_content: str = "") -> Dict:
        """Analyze user's actual writing style using Gemini from their real content"""
        try:
            print(f"🧠 Analyzing user's real writing style using Gemini...")
            
            # Extract actual text content from user's connected apps
            content_samples = []
            

            
                        # Extract Notion content (page titles, content snippets, and detailed content)
            notion_data = user_data.get("notion", {})
            if notion_data and isinstance(notion_data, dict):
                print(f"🔍 DEBUG: Extracting Notion content...")
                
                # ENHANCED: Extract detailed page content first (this is the actual text content)
                detailed_content = notion_data.get("data", {}).get("detailed_pages_content", [])
                if detailed_content and isinstance(detailed_content, list):
                    print(f"🔍 DEBUG: Found {len(detailed_content)} detailed content pages")
                    
                    for i, content_item in enumerate(detailed_content[:5]):  # First 5 detailed content pages
                        try:
                            if content_item.get("success") and content_item.get("content"):
                                content_text = content_item["content"]
                                title = content_item.get("title", f"Notion Page {i+1}")
                                content_type = content_item.get("content_type", "unknown")
                                blocks_count = content_item.get("blocks_count", 0)
                                
                                print(f"🔍 DEBUG: Page {i+1} - Title: '{title}', Content: {len(content_text)} chars, Type: {content_type}, Blocks: {blocks_count}")
                                
                                if len(content_text.strip()) > 10:  # Only add if there's substantial content
                                    content_samples.append({
                                        "source": f"Notion Page Content: {title}",
                                        "content": content_text,
                                        "type": f"page_content_{content_type}"
                                    })
                                    print(f"✅ Notion detailed content added: '{title}' ({len(content_text)} chars, {content_type})")
                                else:
                                    print(f"⚠️ Page {i+1} content too short: {len(content_text)} chars")
                            else:
                                print(f"⚠️ Page {i+1} content fetch failed or empty")
                                
                        except Exception as content_error:
                            print(f"⚠️ Error processing detailed content {i+1}: {str(content_error)}")
                            continue
                else:
                    print(f"⚠️ No detailed Notion content found")
                
                # FALLBACK: Get basic page titles if no detailed content
                pages = notion_data.get("data", {}).get("pages", {})
                if pages and isinstance(pages, dict) and pages.get("data", {}).get("response_data", {}).get("results"):
                    results = pages["data"]["response_data"]["results"]
                    print(f"🔍 DEBUG: Found {len(results)} basic Notion pages (fallback)")
                    
                    for i, result in enumerate(results[:3]):  # First 3 pages
                        try:
                            # Try different ways to extract title
                            title = None
                            
                            # Method 1: Standard title property
                            if result.get("properties", {}).get("title", {}).get("title"):
                                title_array = result["properties"]["title"]["title"]
                                if title_array and len(title_array) > 0:
                                    title = title_array[0].get("plain_text", "")
                            
                            # Method 2: Try "Name" property
                            elif result.get("properties", {}).get("Name", {}).get("title"):
                                title_array = result["properties"]["Name"]["title"]
                                if title_array and len(title_array) > 0:
                                    title = title_array[0].get("plain_text", "")
                            
                            # Method 3: Try direct title field
                            elif result.get("title"):
                                title = result.get("title")
                            
                            # Method 4: Use page URL as fallback
                            elif result.get("url"):
                                title = f"Notion Page {i+1}"
                            
                            print(f"🔍 DEBUG: Page {i+1} title: '{title}'")
                            
                            if title and len(title.strip()) > 3:  # Lower threshold
                                content_samples.append({
                                    "source": "Notion Page Title",
                                    "content": title,
                                    "type": "page_title"
                                })
                                print(f"✅ Notion page title added: '{title}'")
                            
                        except Exception as page_error:
                            print(f"⚠️ Error extracting page {i+1}: {str(page_error)}")
                            continue
                else:
                    print(f"⚠️ No basic Notion pages found or empty results")
                
                # Extract workspace info
                workspace = notion_data.get("workspace", {})
                if workspace and isinstance(workspace, dict):
                    workspace_name = workspace.get("name", "")
                    if workspace_name and len(workspace_name.strip()) > 3:
                        content_samples.append({
                            "source": "Notion Workspace",
                            "content": workspace_name,
                            "type": "workspace_name"
                        })
                        print(f"✅ Notion workspace name added: '{workspace_name}'")
                
                # Extract database content if available
                databases = notion_data.get("data", {}).get("databases", {})
                if databases and isinstance(databases, dict) and databases.get('data'):
                    db_list = databases.get('data', [])
                    for db in db_list[:3]:  # Top 3 databases
                        db_title = ""
                        if db.get('title') and isinstance(db.get('title'), list):
                            db_title = db.get('title')[0].get('plain_text', '') if db.get('title') else ''
                        
                        if db_title and len(db_title.strip()) > 5:
                            content_samples.append({
                                "source": f"Notion Database: {db_title}",
                                "content": db_title,
                                "type": "database_title"
                            })
                            print(f"✅ Notion database title added: '{db_title}'")
            

            
            # FIXED: Extract PDF content for writing style analysis
            if pdf_content and len(pdf_content.strip()) > 10:
                print(f"📄 DEBUG: Extracting PDF content for writing style analysis...")
                print(f"📏 PDF content length: {len(pdf_content)} characters")
                
                # Take first 2000 characters for analysis (to avoid token limits)
                pdf_sample = pdf_content[:2000]
                if len(pdf_content) > 2000:
                    pdf_sample += "... [truncated for analysis]"
                
                content_samples.append({
                    "source": "PDF Content",
                    "content": pdf_sample,
                    "type": "document_content"
                })
                print(f"✅ PDF content added to writing style analysis")
                print(f"📝 PDF sample: '{pdf_sample[:100]}...'")
            elif pdf_content:
                print(f"⚠️ PDF content too short for analysis: {len(pdf_content)} characters")
            else:
                print(f"📄 No PDF content provided for writing style analysis")
            
            if not content_samples:
                print("⚠️ No content samples found for writing style analysis")
                return {
                    "gemini_analysis": "No content available for analysis",
                    "writing_style_detected": False,
                    "recommendations": "Connect more apps and add content to get personalized writing style analysis"
                }
            
            # Prepare content for Gemini analysis
            content_text = "\n\n".join([
                f"[{sample['source']}] {sample['content']}" 
                for sample in content_samples
            ])
            
            print(f"📝 Found {len(content_samples)} content samples for analysis")
            print(f"📏 Total content length: {len(content_text)} characters")
            
            # DEBUG: Show detailed breakdown of content being sent to Gemini
            print(f"🔍 DETAILED CONTENT BREAKDOWN FOR GEMINI:")
            notion_actual_content_count = 0
            for i, sample in enumerate(content_samples):
                print(f"   {i+1}. {sample['source']} ({sample['type']}): {len(sample['content'])} chars")
                print(f"      Preview: {sample['content'][:100]}...")
                if sample['type'] == 'notion_actual_content':
                    notion_actual_content_count += 1
                    print(f"      🎯 THIS IS ACTUAL NOTION PAGE CONTENT!")
                if len(sample['content']) > 100:
                    print(f"      FULL CONTENT: {sample['content']}")
                else:
                    print(f"      FULL CONTENT: {sample['content']}")
            
            print(f"🚀 SENDING TO GEMINI: {len(content_text)} total characters")
            print(f"🎯 Including {notion_actual_content_count} actual Notion page content(s) for context!")
            
            # Create Gemini prompt for writing style analysis
            analysis_prompt = f"""
🎯 COMPREHENSIVE USER WRITING STYLE ANALYSIS

Analyze the following REAL content samples from the user's connected applications (Notion) and uploaded PDF to understand their authentic writing style:

USER'S ACTUAL CONTENT:
{content_text}

ANALYSIS TASK:
Based on their REAL content, analyze this user's writing style, communication patterns, and personality. Focus on their actual writing patterns, not assumptions.

1. **WRITING TONE & STYLE ANALYSIS:**
   - How formal/informal do they naturally write?
   - Do they prefer technical language or simple, everyday words?
   - Are they direct and concise or detailed and descriptive?
   - Do they use personal pronouns (I, we, my) or third person?
   - What's their natural sentence structure preference?

2. **VOCABULARY & WORD CHOICE PATTERNS:**
   - What type of vocabulary do they naturally use?
   - Do they use technical jargon, industry terms, or simple language?
   - Are they more creative/expressive or straightforward/practical?
   - Do they use abbreviations, acronyms, or full words?
   - What's their preferred level of complexity?

3. **COMMUNICATION STRUCTURE & PATTERNS:**
   - How do they naturally organize their thoughts?
   - Do they use bullet points, numbered lists, or flowing paragraphs?
   - Are they more emotional/enthusiastic or factual/analytical?
   - Do they ask questions, make statements, or use commands?
   - How do they transition between ideas?

4. **PERSONALITY REFLECTED IN WRITING:**
   - Are they enthusiastic/energetic or reserved/calm?
   - Do they sound confident/assertive or humble/modest?
   - Are they friendly/casual or professional/formal?
   - Do they use humor, emojis, or stay serious?
   - What emotions do they convey in their writing?

5. **PROFESSIONAL COMMUNICATION STYLE:**
   - How do they present themselves professionally?
   - What's their approach to explaining complex topics?
   - How do they handle formal vs informal situations?
   - What's their preferred level of detail in explanations?

6. **EMAIL WRITING RECOMMENDATIONS:**
   - What tone should emails use to match their natural style?
   - What words and phrases would they naturally use?
   - How formal or casual should the email be?
   - What's their preferred greeting and closing style?
   - How should technical content be presented to match their style?

OUTPUT FORMAT (JSON):
{{
    "writing_tone": "Detailed description of their natural tone (formal/informal/technical/casual)",
    "vocabulary_style": "Type of words they prefer (technical/simple/creative/straightforward)",
    "communication_approach": "How they structure communication (direct/detailed/analytical/emotional)",
    "personality_in_writing": "Their personality reflected in writing (confident/humble/friendly/professional)",
    "professional_style": "How they present themselves professionally",
    "email_style_recommendations": "Specific recommendations for email writing in their style",
    "sample_phrases": ["phrase1", "phrase2", "phrase3", "phrase4", "phrase5"],
    "greeting_preferences": "How they prefer to greet people",
    "closing_preferences": "How they prefer to close communications",
    "technical_communication": "How they explain technical concepts",
    "confidence_level": "High/Medium/Low based on content available",
    "content_sources_analyzed": ["source1", "source2", "source3"]
}}

IMPORTANT: Analyze their ACTUAL writing patterns from the provided content. Focus on how THEY specifically write, not generic categories. Be specific about what you observe in their real content.
"""
            
            # Use Gemini for analysis
            print("🧠 Sending content to Gemini for writing style analysis...")
            model = genai.GenerativeModel('gemini-1.5-flash')
            response = model.generate_content(analysis_prompt)
            
            print("✅ Gemini analysis completed!")
            
            # Parse Gemini response
            try:
                import re
                response_text = response.text
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                
                if json_match:
                    analysis_result = json.loads(json_match.group())
                else:
                    # Fallback if JSON parsing fails
                    analysis_result = {
                        "writing_tone": "Unable to parse - using raw analysis",
                        "gemini_raw_response": response_text,
                        "confidence_level": "Low"
                    }
                
                # Add metadata
                analysis_result["content_samples_analyzed"] = len(content_samples)
                analysis_result["analysis_timestamp"] = datetime.now().isoformat()
                analysis_result["sources_used"] = [sample["source"] for sample in content_samples]
                
                print(f"📊 Writing style analysis results:")
                print(f"   🎯 Tone: {analysis_result.get('writing_tone', 'Unknown')}")
                print(f"   📝 Vocabulary: {analysis_result.get('vocabulary_style', 'Unknown')}")
                print(f"   🎭 Personality: {analysis_result.get('personality_in_writing', 'Unknown')}")
                print(f"   📧 Email style: {analysis_result.get('email_style_recommendations', 'Unknown')}")
                print(f"   🎯 Confidence: {analysis_result.get('confidence_level', 'Unknown')}")
                
                return analysis_result
                
            except json.JSONDecodeError as e:
                print(f"⚠️ Failed to parse Gemini JSON response: {str(e)}")
                return {
                    "gemini_raw_analysis": response.text,
                    "writing_style_detected": True,
                    "confidence_level": "Medium",
                    "note": "Analysis completed but JSON parsing failed",
                    "content_samples_analyzed": len(content_samples)
                }
            
        except Exception as error:
            print(f"❌ Error in Gemini writing style analysis: {str(error)}")
            return {
                "error": str(error),
                "writing_style_detected": False,
                "confidence_level": "Low",
                "fallback_message": "Unable to analyze writing style"
            }

    def compose_personalized_email(self, user_id: str, prompt: str, recipient_email: str, 
                                 subject: str = "", pdf_content: str = "", 
                                 email_template_context: str = "", notion_content: str = "",
                                 refresh_writing_style: bool = False) -> Dict:
        """Compose personalized email using AI with Notion data"""
        try:
            print(f"🤖 Composing personalized email for {user_id}...")
            
            # Fetch user data from connected platforms
            notion_data = self.fetch_user_data_from_notion(user_id)
            
            # Prepare context data with proper null checks
            context_data = {
                "notion": notion_data.get("data", {}) if notion_data and notion_data.get("success") else {},
                "pdf_content": pdf_content or "",
                "email_template_context": email_template_context or "",
                "user_id": user_id,
                # IMPORTANT: Do not include recipient details in model context to avoid hallucination
                "recipient_profile": {}
            }
            
            # DEBUG: Print context being sent to Gemini
            print(f"🔍 DEBUG: Context data being sent to Gemini")
            print(f"🔍 DEBUG: Notion data available: {bool(context_data['notion'])}")
            print(f"🔍 DEBUG: PDF content available: {bool(pdf_content)}")
            
            # 🔍 ANALYZE USER'S PROFILE AND WRITING STYLE
            print("\n" + "="*80)
            print("📊 COMPREHENSIVE USER PROFILE & WRITING STYLE ANALYSIS")
            print("="*80)
            
            # Combine all user data for analysis with correct structure
            user_data_for_analysis = {
                "notion": {"data": context_data["notion"]}
            }
            
            # DEBUG: Print what's being sent for analysis
            print(f"🔍 DEBUG: Data for comprehensive analysis:")
            print(f"   Notion data available: {bool(context_data['notion'])}")
            
            # 🔍 PART 1: ANALYZE USER'S PROFESSIONAL PROFILE
            print("\n" + "="*50)
            print("🎯 PROFESSIONAL PROFILE ANALYSIS")
            print("="*50)
            
            profile_analysis = {
                "professional_background": {"role_type": "Not analyzed", "career_stage": "Not analyzed", "industry": "Not analyzed"},
                "technical_profile": {"skill_level": "Not analyzed"},
                "personality_indicators": {"communication_style": "Not analyzed"},
                "confidence_level": "Low"
            }
            
            # 🔍 PART 2: ANALYZE/CACHE USER'S WRITING STYLE (Fingerprint)
            print("\n" + "="*50)
            print("✍️ WRITING STYLE ANALYSIS (with TTL cache)")
            print("="*50)
            
            writing_style_analysis = self.get_writing_style_fingerprint(
                user_id=user_id,
                user_data=user_data_for_analysis,
                pdf_content=pdf_content,
                force_refresh=refresh_writing_style
            )
            
            # 🔍 PART 3: CREATE COMBINED PERSONALIZATION STRATEGY
            print("\n" + "="*50)
            print("🎯 COMBINED PERSONALIZATION STRATEGY")
            print("="*50)
            
            combined_strategy = self.create_combined_personalization_strategy(
                profile_analysis, 
                writing_style_analysis,
                pdf_content
            )
            
            # Display comprehensive analysis results
            print(f"\n👤 COMPREHENSIVE USER ANALYSIS RESULTS:")
            
            # Profile Analysis Results
            print(f"\n🎯 PROFESSIONAL PROFILE:")
            print(f"   💼 Role Type: {profile_analysis.get('professional_background', {}).get('role_type', 'Not analyzed')}")
            print(f"   📈 Career Stage: {profile_analysis.get('professional_background', {}).get('career_stage', 'Not analyzed')}")
            print(f"   🏢 Industry: {profile_analysis.get('professional_background', {}).get('industry', 'Not analyzed')}")
            print(f"   🛠️ Skill Level: {profile_analysis.get('technical_profile', {}).get('skill_level', 'Not analyzed')}")
            print(f"   💬 Communication Style: {profile_analysis.get('personality_indicators', {}).get('communication_style', 'Not analyzed')}")
            
            # Writing Style Analysis Results
            print(f"\n✍️ WRITING STYLE ANALYSIS:")
            print(f"   🎯 Writing Tone: {writing_style_analysis.get('writing_tone', 'Not analyzed')}")
            print(f"   📝 Vocabulary Style: {writing_style_analysis.get('vocabulary_style', 'Not analyzed')}")
            print(f"   💬 Communication Approach: {writing_style_analysis.get('communication_approach', 'Not analyzed')}")
            print(f"   🎭 Personality in Writing: {writing_style_analysis.get('personality_in_writing', 'Not analyzed')}")
            print(f"   💼 Professional Style: {writing_style_analysis.get('professional_style', 'Not analyzed')}")
            print(f"   📧 Email Style Recommendations: {writing_style_analysis.get('email_style_recommendations', 'Not analyzed')}")
            
            # Combined Strategy Results
            print(f"\n🎯 COMBINED PERSONALIZATION STRATEGY:")
            print(f"   🎨 Recommended Tone: {combined_strategy.get('recommended_tone', 'Not analyzed')}")
            print(f"   📝 Writing Style: {combined_strategy.get('writing_style', 'Not analyzed')}")
            print(f"   💬 Communication Approach: {combined_strategy.get('communication_approach', 'Not analyzed')}")
            print(f"   📧 Email Guidelines: {combined_strategy.get('email_guidelines', 'Not analyzed')}")
            
            # Confidence Levels
            print(f"\n📊 ANALYSIS CONFIDENCE:")
            print(f"   🎯 Profile Confidence: {profile_analysis.get('confidence_level', 'Unknown')}")
            print(f"   ✍️ Writing Style Confidence: {writing_style_analysis.get('confidence_level', 'Unknown')}")
            print(f"   🎯 Combined Strategy Confidence: {combined_strategy.get('overall_confidence', 'Unknown')}")
            
            # Content Sources
            print(f"\n📚 CONTENT SOURCES ANALYZED:")
            print(f"   📊 Profile Sources: Notion profile, pages, databases")
            print(f"   ✍️ Writing Style Sources: {', '.join(writing_style_analysis.get('content_sources_analyzed', [])) if writing_style_analysis.get('content_sources_analyzed') else 'None'}")
            print(f"   📄 Content Samples: {writing_style_analysis.get('content_samples_analyzed', 0)} samples analyzed")

            # Persist analysis to Node → Mongo (auto-save)
            try:
                data_sources = []
                if notion_data and notion_data.get("success"):
                    data_sources.append("Notion")
                if pdf_content:
                    data_sources.append("PDF")

                analysis_payload = {
                    "personalization_level": "High",
                    "data_sources": data_sources or ["custom"],
                    "context_quality": "Very High",
                    "writing_style_analysis": writing_style_analysis or {},
                }

                node_save_analysis(user_id, analysis_payload)
                print("✅ Analysis persisted to Node/Mongo (context_meta cache)")
            except Exception as persist_err:
                print(f"⚠️ Failed to persist analysis to Node: {persist_err}")
            
            # 🔍 DETAILED CONTEXT LOGGING FOR USER VISIBILITY
            print("\n" + "="*80)
            print("🔍 GEMINI CONTEXT ANALYSIS - WHAT USER DATA IS BEING USED")
            print("="*80)
            
            print(f"\n👤 USER ID: {user_id}")
            print(f"📧 RECIPIENT: {recipient_email}")
            print(f"📝 USER PROMPT: {prompt}")
            print(f"📄 PDF CONTENT LENGTH: {len(pdf_content) if pdf_content else 0} characters")
            print(f"🔍 SEARCH QUERY: Not available (search functionality removed)")
            print(f"🌐 SEARCH CONTEXT LENGTH: 0 characters (search functionality removed)")
            print(f"📧 EMAIL TEMPLATE CONTEXT LENGTH: {len(email_template_context) if email_template_context else 0} characters")
            

            
            # Notion Context Analysis
            print(f"\n📋 NOTION CONTEXT:")
            if notion_data and notion_data.get("success"):
                notion_user = notion_data.get("data", {}).get("user", {})
                notion_pages = notion_data.get("data", {}).get("pages", {})
                notion_databases = notion_data.get("data", {}).get("databases", {})
                notion_workspace = notion_data.get("data", {}).get("workspace", {})
                
                print(f"   ✅ Notion Connected: YES")
                print(f"   👤 Notion User: {notion_user.get('name', 'Unknown')}")
                print(f"   📧 Notion Email: {notion_user.get('person', {}).get('email', 'Unknown')}")
                
                # Workspace Analysis
                if notion_workspace and isinstance(notion_workspace, dict):
                    workspace_name = notion_workspace.get('name', 'Unknown')
                    print(f"   🏢 Workspace: {workspace_name}")
                
                # Pages Analysis
                pages_count = 0
                if notion_pages and isinstance(notion_pages, dict) and notion_pages.get('data', {}).get('response_data', {}).get('results'):
                    pages_list = notion_pages['data']['response_data']['results']
                    pages_count = len(pages_list)
                    print(f"   📄 Recent Pages ({pages_count} found):")
                    
                    if pages_count > 0:
                        # Limit to top 5 for display only
                        display_pages = pages_list[:5] if isinstance(pages_list, list) else []
                        for i, page in enumerate(display_pages):
                            # Try different ways to get page title
                            page_title = "Untitled"
                            try:
                                if page.get('properties', {}).get('title', {}).get('title'):
                                    title_array = page['properties']['title']['title']
                                    if title_array and len(title_array) > 0:
                                        page_title = title_array[0].get('plain_text', 'Untitled')
                                elif page.get('properties', {}).get('Name', {}).get('title'):
                                    title_array = page['properties']['Name']['title']
                                    if title_array and len(title_array) > 0:
                                        page_title = title_array[0].get('plain_text', 'Untitled')
                            except:
                                page_title = f"Page {i+1}"
                                
                            page_url = page.get('url', 'No URL')
                            print(f"      {i+1}. {page_title}")
                            print(f"         🔗 {page_url}")
                    else:
                        print(f"      ⚠️ No pages found in workspace")
                        print(f"      💡 Your Notion workspace might be empty")
                        print(f"      📝 Create some pages in Notion to get personalized content")
                else:
                    print(f"   📄 Pages: No pages found")
                    print(f"   💡 TROUBLESHOOTING:")
                    print(f"      1. Make sure you have pages in your Notion workspace")
                    print(f"      2. Check if pages are shared/accessible")
                    print(f"      3. Try creating a test page in Notion")
                    print(f"      4. Reconnect Notion if still not working")
                
                # Databases Analysis
                if notion_databases and isinstance(notion_databases, dict) and notion_databases.get('data'):
                    db_list = notion_databases.get('data', [])
                    print(f"   🗄️ Databases ({len(db_list)} found):")
                    # Limit to top 3 for display only
                    display_dbs = db_list[:3] if isinstance(db_list, list) else []
                    for i, db in enumerate(display_dbs):
                        db_title = db.get('title', [{}])[0].get('plain_text', 'Untitled') if db.get('title') else 'Untitled'
                        print(f"      {i+1}. {db_title}")
                else:
                    print(f"   🗄️ Databases: No databases found")
                
                # Overall Notion content summary
                total_notion_content = pages_count
                if total_notion_content == 0:
                    print(f"   ⚠️ NOTION CONTENT: EMPTY WORKSPACE")
                    print(f"   📝 SOLUTION: Create pages/content in Notion for personalization")
                else:
                    print(f"   ✅ NOTION CONTENT: {total_notion_content} pages available for personalization")
                    
            else:
                print(f"   ❌ Notion Connected: NO")
                print(f"   🔍 Error: {notion_data.get('error', 'Unknown error') if notion_data else 'No data'}")
            

            
            # PDF Context Analysis
            print(f"\n📄 PDF CONTEXT:")
            if pdf_content:
                print(f"   ✅ PDF Content: YES")
                print(f"   📏 Content Length: {len(pdf_content)} characters")
                print(f"   📝 Content Preview: {pdf_content[:200]}...")
                print(f"   📊 Word Count: {len(pdf_content.split())} words")
            else:
                print(f"   ❌ PDF Content: NO")
            
            # Real-time Search Context Analysis
            print(f"\n🔍 REAL-TIME SEARCH CONTEXT:")
            print(f"   ❌ Search Results: NO")
            print(f"   🔍 Search functionality removed")

            # Research Context Analysis
            print(f"\n🔍 RESEARCH CONTEXT:")
            if email_template_context:
                print(f"   ✅ Research Context: YES")
                print(f"   📏 Context Length: {len(email_template_context)} characters")
                print(f"   📝 Preview: {email_template_context[:150]}...")
                
                # Count research references
                research_count = email_template_context.count('RESEARCH CONTEXT:')
                if research_count > 0:
                    print(f"   📊 Research References: {research_count}")
            else:
                print(f"   ❌ Research Context: NO")
                print(f"   🔍 No additional research context provided")
            
            # Context Summary
            total_context_sources = 0
            if notion_data and notion_data.get("success"): total_context_sources += 1
            if pdf_content: total_context_sources += 1
            if email_template_context: total_context_sources += 1
            
            max_sources = 3  # Notion + PDF + Research Context
            print(f"\n📊 CONTEXT SUMMARY:")
            print(f"   🎯 Total Context Sources: {total_context_sources}/{max_sources}")
            print(f"   📋 Notion Data: {'✅ Available' if notion_data and notion_data.get('success') else '❌ Not Available'}")
            print(f"   📄 PDF Data: {'✅ Available' if pdf_content else '❌ Not Available'}")
            print(f"   🔍 Research Context: {'✅ Available' if email_template_context else '❌ Not Available'}")
            
            # Enhanced context quality calculation
            context_quality = "Very High" if total_context_sources >= 3 else "High" if total_context_sources >= 2 else "Medium" if total_context_sources >= 1 else "Low"
            print(f"   🎯 Context Quality: {context_quality}")
            
            print("="*80)
            print("🔍 END OF CONTEXT ANALYSIS")
            print("="*80 + "\n")
            
            # Build embedding-driven context with improved content capture
            context_chunks: List[Dict[str, Any]] = []
            
            # Notion detailed content - capture more pages
            try:
                detailed = context_data["notion"].get("detailed_pages_content", []) if isinstance(context_data.get("notion"), dict) else []
                print(f"🔍 Processing {len(detailed)} Notion pages for context...")
                
                for i, item in enumerate(detailed[:12]):  # Increased from 8 to 12
                    if item.get("success") and item.get("content"):
                        page_title = item.get("title", f"Notion Page {i+1}")
                        content = item["content"]
                        print(f"   📄 Page {i+1}: {page_title} ({len(content)} chars)")
                        
                        # Create larger chunks for better context
                        chunks = self._chunk_text(content, source=f"Notion:{page_title}", chunk_size=1000, overlap=200)
                        context_chunks.extend(chunks)
                        print(f"      ✅ Added {len(chunks)} chunks")
            except Exception as e:
                print(f"⚠️ Error processing Notion content: {e}")
            
            # PDF content - capture more content
            if pdf_content:
                print(f"📄 Processing PDF content ({len(pdf_content)} chars)...")
                pdf_chunks = self._chunk_text(pdf_content, source="PDF", chunk_size=1000, overlap=200)
                context_chunks.extend(pdf_chunks)
                print(f"   ✅ Added {len(pdf_chunks)} PDF chunks")
            
            # Research/email_template_context - capture more content
            if email_template_context:
                print(f"🔍 Processing research context ({len(email_template_context)} chars)...")
                research_chunks = self._chunk_text(email_template_context, source="Research", chunk_size=1000, overlap=200)
                context_chunks.extend(research_chunks)
                print(f"   ✅ Added {len(research_chunks)} research chunks")
            
            print(f"📊 Total context chunks available: {len(context_chunks)}")

            # Rank relevant chunks against the user's prompt with improved selection
            print(f"🔍 Ranking {len(context_chunks)} context chunks against prompt...")
            selected_chunks = self._rank_relevant_chunks(prompt, context_chunks, top_k=20, max_chars=6000)  # Increased limits
            
            # Show top chunks with scores
            print(f"📊 Top context chunks selected:")
            for i, chunk in enumerate(selected_chunks[:5]):
                score = chunk.get('score', 0)
                source = chunk.get('source', 'Unknown')
                text_preview = chunk.get('text', '')[:100] + "..." if len(chunk.get('text', '')) > 100 else chunk.get('text', '')
                print(f"   {i+1}. {source} (score: {score:.3f}): {text_preview}")
            
            # Create intelligent context analysis and guidance
            context_analysis = self._analyze_context_for_email(prompt, selected_chunks)
            
            # Create rich context text with intelligent formatting
            selected_context_text = "\n\n".join([
                f"[{c['source']} | score={c.get('score', 0):.3f}]\n{c['text']}" 
                for c in selected_chunks
            ])
            
            print(f"📝 Total context text length: {len(selected_context_text)} characters")
            print(f"🧠 Context analysis: {context_analysis}")

            # Split prompt into system, style, context, and task segments (full instructions preserved)
            system_prompt = (
                "You are an intelligent email-writing assistant with deep expertise in creating natural, "
                "context-aware emails. Your goal is to write emails that feel human-written, not templated.\n\n"
                "CORE PRINCIPLES:\n"
                "1. **INTELLIGENCE OVER TEMPLATES**: Write naturally, not following rigid formats\n"
                "2. **CONTEXT AWARENESS**: Use provided context where it adds value and credibility\n"
                "3. **NATURAL FLOW**: Create emails that read like they were written by a human expert\n"
                "4. **PROFESSIONAL TONE**: Match the sender's writing style and expertise level\n"
                "5. **LOGICAL STRUCTURE**: Organize content in a way that makes sense for the specific situation\n\n"
                "CONTEXT INTEGRATION:\n"
                "- **ANALYZE** what context is relevant to the user's specific request\n"
                "- **SELECT** details that enhance the email's credibility and value\n"
                "- **WEAVE** context naturally - don't force it into predefined sections\n"
                "- **AVOID** generic language - be specific and intelligent\n\n"
                "OUTPUT: Valid JSON with subject, body, html_body, style_matched, word_count"
            )

            style_segment = f"""
SENDER STYLE FINGERPRINT
- Tone: {writing_style_analysis.get('writing_tone', 'Professional')}
- Approach: {writing_style_analysis.get('communication_approach', 'Direct')}
- Vocabulary: {writing_style_analysis.get('vocabulary_style', 'Standard')}
- Greeting Prefs: {writing_style_analysis.get('greeting_preferences', '')}
- Closing Prefs: {writing_style_analysis.get('closing_preferences', '')}
"""

            context_segment = f"""
CONTEXT ANALYSIS & GUIDANCE
{context_analysis}

TOP RELEVANT CONTENT CHUNKS
{selected_context_text if selected_context_text else '[No additional context selected]'}

INSTRUCTIONS: Use the context analysis above to understand what type of email to write and how to use the available context. 
Reference specific details from the chunks below where they add value to your email.
"""

            task_segment = f"""
🎯 INTELLIGENT EMAIL COMPOSITION TASK

USER REQUEST: {prompt}
RECIPIENT: [Not provided – do not assume details]
SUBJECT: {subject if subject else '[Generate professional subject]'}

ANALYSIS INSTRUCTIONS:
1) **INTELLIGENTLY ANALYZE** the user's prompt and context
2) **UNDERSTAND** what type of email is needed (security update, business proposal, etc.)
3) **IDENTIFY** the most relevant context from Notion pages, PDF content, and research
4) **CREATE** a natural, professional email that flows logically
5) **INTEGRATE** context intelligently - don't force it, weave it naturally

CONTEXT INTEGRATION APPROACH:
- **ANALYZE** what context is most relevant to the user's request
- **SELECT** specific details that add value and credibility
- **WEAVE** context naturally into the email flow
- **AVOID** generic templates - be specific and intelligent
- **SHOW** understanding of the sender's expertise and background

EMAIL REQUIREMENTS:
- **NATURAL FLOW**: Write like a human, not a template
- **CONTEXT USAGE**: Reference specific details from provided context
- **PROFESSIONAL TONE**: Match the sender's writing style
- **LENGTH**: Comprehensive but not forced (150-300 words)
- **STRUCTURE**: Logical flow with clear purpose and next steps
- **FORMATTING**: Use **bold** for emphasis where natural

OUTPUT FORMAT (JSON)
{{
  "subject": "Professional subject that reflects the email content",
  "body": "[Write a natural, professional email that flows logically. Use context intelligently where it adds value. Structure should feel natural, not forced.]",
  "html_body": "[Convert the body to HTML with proper <p> tags and <strong> for bold text]",
  "style_matched": "How the sender's writing style was naturally incorporated",
  "word_count": "Actual word count"
}}
"""
            
            # Use Gemini Flash 1.5 for email composition with segmented prompt
            print("🧠 Using Gemini Flash 1.5 for email composition with segmented prompt...")
            
            # 🔍 DEBUG: Show the analysis process
            print("\n" + "="*80)
            print("🧠 CHAIN OF THOUGHT ANALYSIS PROCESS")
            print("="*80)
            print(f"📧 Email Type Analysis: Analyzing user prompt for email type...")
            print(f"🎯 Context Strategy: Determining appropriate sender context...")
            print(f"📝 Content Planning: Planning email structure and content...")
            print(f"✍️ Email Generation: Generating context-aware email...")
            print("="*80)
            
            # 🔍 DEBUG: Show the actual prompt being sent to Gemini
            print("\n" + "="*80)
            print("🤖 ACTUAL PROMPT SENT TO GEMINI")
            print("="*80)
            # Combine segments for final model input
            full_prompt = (
                "SYSTEM\n" + system_prompt + "\n\n" +
                "STYLE\n" + style_segment + "\n\n" +
                "CONTEXT\n" + context_segment + "\n\n" +
                "TASK\n" + task_segment + "\n\n" +
                "FINAL INSTRUCTION: Write naturally and intelligently. Use context where it adds value, "
                "but don't force it into rigid templates. Create an email that feels like it was written "
                "by a human expert who understands the situation and can communicate clearly. "
                "Focus on natural flow and professional tone."
            )
            print(full_prompt)
            print("="*80)
            print("🤖 END OF GEMINI PROMPT")
            print("="*80 + "\n")
            
            model = genai.GenerativeModel('gemini-1.5-flash')
            response = model.generate_content(full_prompt)
            
            # Parse AI response
            try:
                # Clean and prepare the response text
                response_text = response.text.strip()
                
                # Remove common Gemini formatting artifacts
                response_text = self._clean_gemini_response(response_text)
                
                print(f"🔍 Cleaned response text: {response_text[:500]}...")
                
                # 🔍 DEBUG: Show Gemini's response
                print("\n" + "="*80)
                print("🤖 GEMINI RESPONSE")
                print("="*80)
                print(response_text)
                print("="*80)
                print("🤖 END OF GEMINI RESPONSE")
                print("="*80 + "\n")
                
                # Look for JSON in the response with better parsing
                import re
                import json
                
                # Try multiple JSON extraction strategies
                email_data = None
                
                # Strategy 1: Look for complete JSON objects with validation
                json_patterns = [
                    r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}',  # Balanced braces
                    r'\{[^}]*\}',  # Simple JSON object
                    r'\{.*?\}',  # Non-greedy match
                ]
                
                for pattern in json_patterns:
                    try:
                        json_match = re.search(pattern, response_text, re.DOTALL)
                        if json_match:
                            json_str = json_match.group()
                            print(f"🔍 Found JSON pattern: {pattern}")
                            print(f"🔍 Extracted JSON string: {json_str[:200]}...")
                            
                            # Validate JSON structure before parsing
                            if self._validate_json_structure(json_str):
                                # Try to parse the JSON
                                email_data = json.loads(json_str)
                                print(f"✅ JSON parsed successfully!")
                                break
                            else:
                                print(f"⚠️ JSON structure validation failed for pattern {pattern}")
                                continue
                    except json.JSONDecodeError as e:
                        print(f"⚠️ Pattern {pattern} failed: {str(e)}")
                        continue
                
                # Strategy 2: If no valid JSON found, try to extract key-value pairs
                if not email_data:
                    print("⚠️ No valid JSON found, trying to extract key-value pairs...")
                    try:
                        # Look for common email fields
                        subject_match = re.search(r'"subject"\s*:\s*"([^"]+)"', response_text)
                        body_match = re.search(r'"body"\s*:\s*"([^"]+)"', response_text)
                        html_body_match = re.search(r'"html_body"\s*:\s*"([^"]+)"', response_text)
                        
                        if subject_match or body_match:
                            email_data = {
                                "subject": subject_match.group(1) if subject_match else (subject if subject else "Re: Your Message"),
                                "body": body_match.group(1) if body_match else response_text,
                                "html_body": html_body_match.group(1) if html_body_match else self._convert_to_html_format(response_text),
                                "recipient_email": recipient_email,
                                "composed_at": datetime.now().isoformat(),
                                "ai_model": "gemini-1.5-flash"
                            }
                            print(f"✅ Extracted key-value pairs successfully!")
                        else:
                            raise ValueError("No email fields found")
                    except Exception as e:
                        print(f"⚠️ Key-value extraction failed: {str(e)}")
                
                # Strategy 3: Final fallback - treat entire response as email body
                if not email_data:
                    print("⚠️ All parsing strategies failed, using fallback HTML conversion")
                    email_data = {
                        "subject": subject if subject else "Re: Your Message",
                        "body": response_text,  # Plain text version
                        "html_body": self._convert_to_html_format(response_text),  # HTML version
                        "recipient_email": recipient_email,
                        "composed_at": datetime.now().isoformat(),
                        "ai_model": "gemini-1.5-flash"
                    }
                
                # Ensure required fields
                if not email_data.get("subject"):
                    email_data["subject"] = subject if subject else "Re: Your Message"
                
                if not email_data.get("body"):
                    email_data["body"] = response_text
                
                # Generate HTML body if not provided
                if not email_data.get("html_body"):
                    # Test the HTML conversion with a sample
                    test_text = "**This is a test bold text** and this is normal text."
                    self._test_html_conversion(test_text)
                    
                    html_body = self._convert_to_html_format(email_data.get("body", response_text))
                    email_data["html_body"] = html_body
                
                # Validate and fix formatting issues
                email_data = self._validate_and_fix_email_formatting(email_data)
                
                # Ensure HTML body is properly set after validation
                if not email_data.get("html_body"):
                    html_body = self._convert_to_html_format(email_data.get("body", ""))
                    email_data["html_body"] = html_body
                
                # Debug: Print the final email data
                print(f"🔍 DEBUG: Final email data:")
                print(f"   Body length: {len(email_data.get('body', ''))}")
                print(f"   HTML body length: {len(email_data.get('html_body', ''))}")
                print(f"   HTML body contains <strong>: {'<strong>' in email_data.get('html_body', '')}")
                print(f"   HTML body preview: {email_data.get('html_body', '')[:200]}...")
                
                # Test: Create a simple HTML test
                test_html = "<p>Hi [Name],</p><p>This is a <strong>test bold text</strong> to verify formatting.</p>"
                print(f"   Test HTML: {test_html}")
                print(f"   Test contains <strong>: {'<strong>' in test_html}")
                
                # Add metadata
                email_data["recipient_email"] = recipient_email
                email_data["composed_at"] = datetime.now().isoformat()
                email_data["ai_model"] = "gemini-1.5-flash"
                
                # Create analysis summary
                analysis = {
                    "personalization_level": "High" if (notion_data and notion_data.get("success")) else "Medium",
                    "data_sources": [],
                    "context_quality": "Good",
                    "notion_data_available": notion_data and notion_data.get("success", False),
                    "pdf_context_available": bool(pdf_content),
                    "writing_style_analysis": writing_style_analysis
                }
                
                if notion_data and notion_data.get("success"):
                    analysis["data_sources"].append("Notion")
                if pdf_content:
                    analysis["data_sources"].append("PDF")
                # Search functionality removed
                
                # Add detailed context data for user visibility
                context_analysis = {
                    "notion_context": {
                        "connected": notion_data and notion_data.get("success", False),
                        "user_data": notion_data.get("data", {}).get("user", {}) if notion_data else {},
                        "pages": notion_data.get("data", {}).get("pages", {}) if notion_data else {},
                        "databases": notion_data.get("data", {}).get("databases", {}) if notion_data else {},
                        "error": notion_data.get("error") if notion_data and not notion_data.get("success") else None
                    },
                    "pdf_context": {
                        "available": bool(pdf_content),
                        "content_length": len(pdf_content) if pdf_content else 0,
                        "word_count": len(pdf_content.split()) if pdf_content else 0,
                        "preview": pdf_content[:200] + "..." if pdf_content and len(pdf_content) > 200 else pdf_content
                    },
                    "research_context": {
                        "available": bool(email_template_context),
                        "context_length": len(email_template_context) if email_template_context else 0,
                        "research_count": email_template_context.count('RESEARCH CONTEXT:') if email_template_context else 0,
                        "preview": email_template_context[:200] + "..." if email_template_context and len(email_template_context) > 200 else email_template_context
                    },
                    "total_context_sources": len([s for s in ["Notion", "PDF", "Research Context"] if 
                        (s == "Notion" and notion_data and notion_data.get("success")) or
                        (s == "PDF" and pdf_content) or
                        (s == "Research Context" and email_template_context)]),
                    "context_quality": "Very High" if (total_context_sources >= 3) else "High" if (total_context_sources >= 2) else "Medium" if (total_context_sources >= 1) else "Low"
                }
                
                print(f"✅ Email composed successfully!")
                print(f"📧 Subject: {email_data['subject']}")
                print(f"📝 Body length: {len(email_data['body'])} characters")
                print(f"🎯 Writing Style Matched: {email_data.get('writing_style_matched', 'User style applied')}")
                print(f"📊 Personalization Source: {email_data.get('personalization_source', 'User content')}")
                
                return {
                    "success": True,
                    "email": email_data,
                    "analysis": analysis,
                    "context_analysis": context_analysis,  # 🔍 ADDED: Detailed context breakdown
                    "context_data": {
                        "notion_connected": notion_data and notion_data.get("success", False),
                        "pdf_provided": bool(pdf_content),
                        "research_context_provided": bool(email_template_context)
                    }
                }
                
            except Exception as e:
                print(f"⚠️ Error in AI response parsing: {str(e)}")
                print(f"🔍 Response text preview: {response_text[:500]}...")
                
                # Fallback: create email from raw response
                email_data = {
                    "subject": subject if subject else "Re: Your Message",
                    "body": response_text,
                    "html_body": self._convert_to_html_format(response_text),
                    "recipient_email": recipient_email,
                    "composed_at": datetime.now().isoformat(),
                    "ai_model": "gemini-1.5-flash",
                    "writing_style_matched": "Fallback generation - user style attempted",
                    "personalization_source": "Available user content with fallback parsing"
                }
                
                return {
                    "success": True,
                    "email": email_data,
                    "analysis": {
                        "personalization_level": "Medium",
                        "data_sources": ["AI Generation"],
                        "context_quality": "Basic",
                        "note": "Used fallback email generation due to parsing error",
                        "error_details": str(e)
                    }
                }
            
        except Exception as error:
            print(f"❌ Error composing personalized email: {str(error)}")
            return {
                "success": False,
                "error": str(error),
                "email": None
            }

    def _clean_gemini_response(self, response_text: str) -> str:
        """Clean Gemini response text to improve JSON parsing"""
        try:
            # Remove common Gemini formatting artifacts
            cleaned = response_text
            
            # Remove markdown code blocks
            cleaned = re.sub(r'```json\s*', '', cleaned)
            cleaned = re.sub(r'```\s*$', '', cleaned)
            
            # Remove leading/trailing whitespace and newlines
            cleaned = cleaned.strip()
            
            # Fix common JSON formatting issues
            # Remove trailing commas before closing braces
            cleaned = re.sub(r',(\s*[}\]])', r'\1', cleaned)
            
            # Fix unescaped quotes in values
            cleaned = re.sub(r'([^\\])"([^"]*?)([^\\])"', r'\1"\2\3"', cleaned)
            
            # Remove any non-printable characters
            cleaned = ''.join(char for char in cleaned if char.isprintable() or char in '\n\r\t')
            
            print(f"🔍 Cleaned Gemini response:")
            print(f"   Original length: {len(response_text)}")
            print(f"   Cleaned length: {len(cleaned)}")
            print(f"   Contains ```json: {'```json' in response_text}")
            print(f"   Contains ```: {'```' in response_text}")
            
            return cleaned
            
        except Exception as e:
            print(f"⚠️ Error cleaning Gemini response: {str(e)}")
            return response_text

    def _analyze_context_for_email(self, prompt: str, selected_chunks: List[Dict[str, Any]]) -> str:
        """Intelligently analyze context to provide guidance for email writing"""
        try:
            # Analyze the prompt to understand what type of email is needed
            prompt_lower = prompt.lower()
            
            # Identify email type and context needs
            if any(word in prompt_lower for word in ['security', 'vulnerability', 'update', 'critical']):
                email_type = "Security Update"
                context_focus = "technical details, urgency, action items"
            elif any(word in prompt_lower for word in ['business', 'proposal', 'pitch', 'sales']):
                email_type = "Business Proposal"
                context_focus = "company background, expertise, value proposition"
            elif any(word in prompt_lower for word in ['connect', 'network', 'introduction']):
                email_type = "Networking"
                context_focus = "professional background, mutual interests, value"
            elif any(word in prompt_lower for word in ['support', 'help', 'issue', 'problem']):
                email_type = "Support/Help"
                context_focus = "problem understanding, expertise, solution approach"
            else:
                email_type = "General Communication"
                context_focus = "relevant background, context, purpose"
            
            # Analyze available context sources
            context_sources = {}
            for chunk in selected_chunks:
                source = chunk.get('source', 'Unknown')
                if 'Notion:' in source:
                    context_sources['notion'] = context_sources.get('notion', 0) + 1
                elif 'PDF' in source:
                    context_sources['pdf'] = context_sources.get('pdf', 0) + 1
                elif 'Research' in source:
                    context_sources['research'] = context_sources.get('research', 0) + 1
            
            # Create intelligent guidance
            guidance = f"Email Type: {email_type}\n"
            guidance += f"Context Focus: {context_focus}\n"
            guidance += f"Available Sources: {', '.join([f'{k}: {v} chunks' for k, v in context_sources.items()])}\n"
            
            # Add specific guidance based on email type
            if email_type == "Security Update":
                guidance += "Key Elements: urgency, technical details, clear action steps, professional tone\n"
                guidance += "Context Usage: Reference specific documents, technical specifications, timeline details"
            elif email_type == "Business Proposal":
                guidance += "Key Elements: value proposition, expertise demonstration, clear next steps\n"
                guidance += "Context Usage: Reference company achievements, expertise areas, relevant experience"
            elif email_type == "Networking":
                guidance += "Key Elements: mutual value, professional background, clear purpose\n"
                guidance += "Context Usage: Reference relevant experience, achievements, mutual interests"
            
            return guidance
            
        except Exception as e:
            print(f"⚠️ Error analyzing context: {str(e)}")
            return "Context analysis unavailable - proceed with available information"

    def _validate_json_structure(self, json_str: str) -> bool:
        """Validate JSON structure before parsing"""
        try:
            # Basic structure checks
            if not json_str.startswith('{') or not json_str.endswith('}'):
                return False
            
            # Check for balanced braces
            brace_count = 0
            for char in json_str:
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                if brace_count < 0:
                    return False
            
            if brace_count != 0:
                return False
            
            # Check for basic email fields
            required_fields = ['subject', 'body']
            for field in required_fields:
                if f'"{field}"' not in json_str:
                    print(f"⚠️ Missing required field: {field}")
                    return False
            
            # Check for proper quote structure
            quote_count = json_str.count('"')
            if quote_count % 2 != 0:
                print(f"⚠️ Unbalanced quotes: {quote_count}")
                return False
            
            print(f"✅ JSON structure validation passed")
            return True
            
        except Exception as e:
            print(f"⚠️ JSON structure validation error: {str(e)}")
            return False

    def _convert_to_html_format(self, text: str) -> str:
        """Convert plain text email to HTML format with proper formatting"""
        try:
            print(f"🔍 DEBUG: Converting text to HTML:")
            print(f"   Input text: {text[:200]}...")
            
            # First, normalize line breaks
            text = text.replace('\r\n', '\n').replace('\r', '\n')
            
            # CRITICAL: Convert **bold** to <strong>bold</strong> BEFORE splitting lines
            # This ensures we catch all bold patterns
            print(f"   Text contains **bold**: {'**' in text}")
            
            # Convert **bold** to <strong>bold</strong> (handle multiple instances)
            text = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', text)
            
            print(f"   After bold conversion: {text[:200]}...")
            print(f"   Contains <strong>: {'<strong>' in text}")
            
            # Split into lines
            lines = text.split('\n')
            html_lines = []
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                # Clean up broken formatting first
                # Remove excessive asterisks (more than 2)
                line = re.sub(r'\*{3,}', '**', line)
                
                # Fix broken bold patterns like ***text*** or ****text****
                line = re.sub(r'\*{3,}([^*]+)\*{3,}', r'**\1**', line)
                
                # Convert any remaining **bold** to <strong>bold</strong>
                line = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', line)
                
                # Convert *italic* to <em>italic</em> (handle multiple instances)
                line = re.sub(r'\*(.*?)\*', r'<em>\1</em>', line)
                
                # Convert bullet points to proper HTML lists
                if line.startswith('• ') or line.startswith('- ') or line.startswith('* '):
                    line = f"<li>{line[2:]}</li>"
                    html_lines.append(line)
                else:
                    # Wrap in paragraph tags
                    html_lines.append(f"<p>{line}</p>")
            
            # Join with line breaks
            html_body = '\n'.join(html_lines)
            
            # Handle bullet points by wrapping consecutive <li> tags in <ul>
            html_body = re.sub(r'(<li>.*?</li>)(\s*<li>.*?</li>)*', lambda m: f"<ul>{m.group(0)}</ul>", html_body, flags=re.DOTALL)
            
            # Replace double line breaks with proper spacing
            html_body = html_body.replace('<p></p>', '<br>')
            
            # Add proper email styling with better structure
            styled_html = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="UTF-8">
                <meta name="viewport" content="width=device-width, initial-scale=1.0">
            </head>
            <body style="margin: 0; padding: 20px; font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <div style="max-width: 600px; margin: 0 auto;">
                    {html_body}
                </div>
            </body>
            </html>
            """
            
            # Ensure the HTML is properly formatted for display
            final_html = styled_html.strip()
            
            # Debug: Print the HTML being generated
            print(f"🔍 DEBUG: Generated HTML preview:")
            print(f"   Length: {len(final_html)} characters")
            print(f"   Contains <strong>: {'<strong>' in final_html}")
            print(f"   Contains <p>: {'<p>' in final_html}")
            print(f"   Final HTML preview: {final_html[:300]}...")
            
            return final_html
            
        except Exception as e:
            print(f"⚠️ Error converting to HTML: {str(e)}")
            # Fallback: simple HTML wrapping with basic styling
            return f"""
            <div style="font-family: Arial, sans-serif; line-height: 1.6; color: #333;">
                <p>{text.replace(chr(10), '</p><p>')}</p>
            </div>
            """.strip()

    def _test_html_conversion(self, text: str) -> str:
        """Test function to verify HTML conversion"""
        print(f"🧪 TESTING HTML CONVERSION:")
        print(f"   Input: {text}")
        result = self._convert_to_html_format(text)
        print(f"   Output: {result}")
        return result

    def _validate_and_fix_email_formatting(self, email_data: Dict) -> Dict:
        """Validate and fix email formatting issues"""
        try:
            body = email_data.get("body", "")
            
            # CRITICAL: Clean up broken formatting first
            # 1. Remove excessive asterisks (more than 2)
            body = re.sub(r'\*{3,}', '**', body)
            
            # 2. Fix broken bold patterns like ***text*** or ****text****
            body = re.sub(r'\*{3,}([^*]+)\*{3,}', r'**\1**', body)
            
            # 3. Fix single asterisk bold formatting
            body = re.sub(r'\*([^*]+)\*', r'**\1**', body)
            
            # 4. Clean up spacing around bold text
            body = re.sub(r'\s+\*\*([^*]+)\*\*\s+', r' **\1** ', body)
            
            # 5. Remove any remaining broken asterisk patterns
            body = re.sub(r'\*{2,}([^*]*?)\*{2,}', r'**\1**', body)
            
            # 6. Ensure proper line breaks
            body = body.replace('\n\n\n', '\n\n').replace('\n\n\n\n', '\n\n')
            
            # 7. Clean up extra spaces
            body = re.sub(r' +', ' ', body)
            body = re.sub(r'\n +', '\n', body)
            
            # 8. Ensure proper email structure
            if not body.strip():
                body = "Hi,\n\nThank you for your message.\n\nBest regards,\n[Sender]"
            
            # 9. Validate word count (50-150 words)
            word_count = len(body.split())
            if word_count < 50:
                print(f"⚠️ Email too short ({word_count} words), adding more content...")
                body += "\n\nI look forward to hearing from you and discussing this further."
            elif word_count > 150:
                print(f"⚠️ Email too long ({word_count} words), trimming content...")
                lines = body.split('\n')
                essential_lines = []
                current_word_count = 0
                for line in lines:
                    line_words = len(line.split())
                    if current_word_count + line_words <= 150:
                        essential_lines.append(line)
                        current_word_count += line_words
                    else:
                        break
                body = '\n'.join(essential_lines)
                body += "\n\nBest regards,\n[Sender]"
            
            # 10. Final cleanup - remove any remaining broken formatting
            body = re.sub(r'\*{2,}', '**', body)  # Replace any remaining multiple asterisks
            
            # Update the email data
            email_data["body"] = body
            
            # Regenerate HTML if needed
            if email_data.get("html_body"):
                email_data["html_body"] = self._convert_to_html_format(body)
            
            # Final formatting validation
            final_word_count = len(body.split())
            email_data["word_count"] = final_word_count
            email_data["formatting_status"] = "✅ Perfect formatting applied"
            
            print(f"✅ Email formatting validated: {final_word_count} words, bold formatting cleaned")
            
            return email_data
            
        except Exception as e:
            print(f"⚠️ Error validating email formatting: {str(e)}")
            return email_data

    def validate_csv_format(self, csv_data: str) -> Dict:
        """Validate CSV format and return validation result"""
        try:
            import csv
            import io
            
            csv_file = io.StringIO(csv_data)
            reader = csv.DictReader(csv_file)
            
            # Check if required columns exist
            fieldnames = reader.fieldnames
            if not fieldnames:
                return {
                    "valid": False,
                    "error": "CSV file is empty or has no headers"
                }
            
            if 'email' not in fieldnames:
                return {
                    "valid": False,
                    "error": "CSV must contain 'email' column"
                }
            
            # Count valid rows
            valid_emails = []
            invalid_rows = []
            row_number = 1  # Start from 1 for user-friendly numbering
            
            for row in reader:
                row_number += 1
                email = row.get('email', '').strip()
                name = row.get('name', '').strip()
                
                if email:
                    # Basic email validation
                    if '@' in email and '.' in email.split('@')[1]:
                        valid_emails.append({
                            'name': name,
                            'email': email,
                            'row': row_number
                        })
                    else:
                        invalid_rows.append({
                            'row': row_number,
                            'email': email,
                            'name': name,
                            'error': 'Invalid email format'
                        })
                else:
                    invalid_rows.append({
                        'row': row_number,
                        'email': email,
                        'name': name,
                        'error': 'Empty email address'
                    })
            
            return {
                "valid": len(valid_emails) > 0,
                "valid_emails_count": len(valid_emails),
                "invalid_rows_count": len(invalid_rows),
                "valid_emails": valid_emails,
                "invalid_rows": invalid_rows,
                "total_rows": row_number - 1,
                "fieldnames": fieldnames
            }
            
        except Exception as e:
            return {
                "valid": False,
                "error": f"CSV parsing error: {str(e)}"
            }

    def process_csv_and_send_batch_emails(self, user_id: str, prompt: str, csv_data: str, 
                                        subject: str = "", pdf_content: str = "", 
                                        email_template_context: str = "", batch_size: int = 12,
                                        use_existing_template: bool = False, template_body: str = "", 
                                        template_html_body: str = "", notion_content: str = "",
                                        refresh_writing_style: bool = False) -> Dict:
        """Process CSV file and send personalized emails in batches - OPTIMIZED VERSION"""
        try:
            import time
            import re
            
            print(f"📧 Processing CSV batch email for {user_id}...")
            
            # Validate CSV format first
            validation = self.validate_csv_format(csv_data)
            if not validation["valid"]:
                return {
                    "success": False,
                    "error": validation["error"],
                    "validation_details": validation
                }
            
            recipients = validation["valid_emails"]
            print(f"📧 Found {len(recipients)} valid recipients in CSV")
            
            if validation["invalid_rows_count"] > 0:
                print(f"⚠️ Warning: {validation['invalid_rows_count']} invalid rows found")
            
            # 🚀 OPTIMIZATION: Use existing template or generate ONE email template with Gemini
            if use_existing_template and template_body and template_html_body:
                print("📧 Using existing email template from preview...")
                master_subject = subject or "Your Message"
                master_body = template_body
                master_html_body = template_html_body
                # For existing template, use first recipient as template reference
                template_recipient = recipients[0]
                print(f"✅ Using existing template successfully!")
                print(f"📧 Subject: {master_subject}")
                print(f"📝 Body length: {len(master_body)} characters")
                print(f"👤 Template recipient: {template_recipient['name']} ({template_recipient['email']})")
            else:
                print("🤖 Generating master email template with Gemini...")
                
                # Use the first recipient as template (we'll replace the name/email later)
                template_recipient = recipients[0]
                
                # Generate the master email template
                master_email_result = self.compose_personalized_email(
                    user_id=user_id,
                    prompt=prompt,
                    recipient_email=template_recipient['email'],
                    subject=subject,
                    pdf_content=pdf_content,
                    email_template_context=email_template_context,
                    notion_content=notion_content,
                    refresh_writing_style=refresh_writing_style
                )
                
                if not master_email_result.get("success"):
                    return {
                        "success": False,
                        "error": f"Failed to generate master email template: {master_email_result.get('error')}"
                    }
                
                master_email_data = master_email_result.get("email", {})
                master_subject = master_email_data.get("subject", subject or "Your Message")
                master_body = master_email_data.get("body", "")
                master_html_body = master_email_data.get("html_body", "")
                
                print(f"✅ Master email template generated successfully!")
                print(f"📧 Subject: {master_subject}")
                print(f"📝 Body length: {len(master_body)} characters")
                print(f"👤 Template recipient: {template_recipient['name']} ({template_recipient['email']})")
            
            # Process in batches
            total_recipients = len(recipients)
            batches = [recipients[i:i + batch_size] for i in range(0, total_recipients, batch_size)]
            
            results = {
                "success": True,
                "total_recipients": total_recipients,
                "total_batches": len(batches),
                "batch_size": batch_size,
                "sent_emails": [],
                "failed_emails": [],
                "batch_results": [],
                "validation_summary": {
                    "valid_emails_count": validation["valid_emails_count"],
                    "invalid_rows_count": validation["invalid_rows_count"],
                    "total_rows": validation["total_rows"]
                },
                "optimization": {
                    "gemini_calls": 0 if use_existing_template else 1,  # 0 if using existing template, 1 if generating new
                    "template_reused": total_recipients - 1,
                    "template_source": "existing_preview" if use_existing_template else "newly_generated"
                }
            }
            
            for batch_num, batch in enumerate(batches, 1):
                print(f"📧 Processing batch {batch_num}/{len(batches)} with {len(batch)} recipients")
                
                batch_result = {
                    "batch_number": batch_num,
                    "recipients_in_batch": len(batch),
                    "sent": [],
                    "failed": []
                }
                
                for recipient in batch:
                    try:
                        # 🚀 FAST PERSONALIZATION: Just replace name and email in the template
                        personalized_body = self._personalize_email_template(master_body, recipient['name'], recipient['email'])
                        personalized_html_body = self._personalize_email_template(master_html_body, recipient['name'], recipient['email'])
                        
                        # Create personalized email data
                        personalized_email_data = {
                            "subject": master_subject,
                            "body": personalized_body,
                            "html_body": personalized_html_body,
                            "recipient_email": recipient['email'],
                            "composed_at": datetime.now().isoformat(),
                            "ai_model": "gemini-1.5-flash",
                            "personalization_method": "template_reuse",
                            "original_template_recipient": template_recipient['email']
                        }
                        
                        # Send the personalized email
                        send_result = self.send_composed_email(user_id, personalized_email_data)
                        
                        if send_result.get("success"):
                            batch_result["sent"].append({
                                "name": recipient['name'],
                                "email": recipient['email'],
                                "message_id": send_result.get("message_id", "unknown")
                            })
                            results["sent_emails"].append(recipient['email'])
                            print(f"✅ Sent personalized email to {recipient['name']} ({recipient['email']})")
                        else:
                            batch_result["failed"].append({
                                "name": recipient['name'],
                                "email": recipient['email'],
                                "error": send_result.get("error", "Send failed")
                            })
                            results["failed_emails"].append(recipient['email'])
                            print(f"❌ Failed to send email to {recipient['email']}: {send_result.get('error')}")
                    
                    except Exception as e:
                        batch_result["failed"].append({
                            "name": recipient['name'],
                            "email": recipient['email'],
                            "error": str(e)
                        })
                        results["failed_emails"].append(recipient['email'])
                        print(f"❌ Exception for {recipient['email']}: {str(e)}")
                
                results["batch_results"].append(batch_result)
                
                # Add delay between batches to avoid rate limiting
                if batch_num < len(batches):
                    print(f"⏳ Waiting 2 seconds before next batch...")
                    time.sleep(2)
            
            print(f"📧 Batch email processing complete: {len(results['sent_emails'])} sent, {len(results['failed_emails'])} failed")
            print(f"🚀 Optimization: Only 1 Gemini call for {total_recipients} emails!")
            
            return results
            
        except Exception as e:
            print(f"❌ CSV batch processing error: {str(e)}")
            return {
                "success": False,
                "error": f"CSV processing failed: {str(e)}"
            }

    def _personalize_email_template(self, template_text: str, recipient_name: str, recipient_email: str) -> str:
        """Personalize email template by replacing placeholders with recipient info"""
        try:
            # Replace common placeholders
            personalized = template_text
            
            # Replace [Name] or [name] with actual name
            personalized = re.sub(r'\[Name\]|\[name\]', recipient_name, personalized, flags=re.IGNORECASE)
            
            # Replace [Email] or [email] with actual email
            personalized = re.sub(r'\[Email\]|\[email\]', recipient_email, personalized, flags=re.IGNORECASE)
            
            # Replace generic greetings
            personalized = re.sub(r'Hi \[.*?\]', f'Hi {recipient_name}', personalized, flags=re.IGNORECASE)
            personalized = re.sub(r'Dear \[.*?\]', f'Dear {recipient_name}', personalized, flags=re.IGNORECASE)
            personalized = re.sub(r'Hello \[.*?\]', f'Hello {recipient_name}', personalized, flags=re.IGNORECASE)
            
            # Replace the template recipient's email with the actual recipient's email
            # This handles cases where the template was generated with a specific email
            personalized = re.sub(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', recipient_email, personalized)
            
            return personalized
            
        except Exception as e:
            print(f"⚠️ Error personalizing template: {str(e)}")
            return template_text  # Return original if personalization fails

    def send_composed_email(self, user_id: str, email_data: Dict) -> Dict:
        """Send composed email via Node (Nodemailer). Composio Gmail tools removed."""
        try:
            print(f"📤 Forwarding email to Node (Nodemailer) for user {user_id}...")
            payload = {
                    "recipient_email": email_data.get("recipient_email"),
                    "subject": email_data.get("subject"),
                    "body": email_data.get("body"),
                "html_body": email_data.get("html_body"),
                "user_id": user_id,
            }
            result = node_send_email(payload)
            return { "success": True, "node": result }
        except Exception as error:
            print(f"❌ Error forwarding email to Node: {str(error)}")
            return { "success": False, "error": str(error), "message_id": None }

    def test_tool_availability(self, user_id: str) -> Dict:
        """Test which tools are actually available"""
        try:
            print(f"🧪 Testing tool availability for {user_id}...")
            
            # Get all available tools
            tools_result = self.list_available_tools(user_id)
            
            if not tools_result["success"]:
                return {
                    "success": False,
                    "error": "No tools available for testing",
                    "results": {}
                }
            
            # Test specific tools we need (Gmail tools removed)
            test_tools = {
                "github": ["GITHUB_GET_THE_AUTHENTICATED_USER", "GITHUB_LIST_ISSUE_COMMENTS", "GITHUB_GET_A_REPOSITORY_README", "GITHUB_LIST_PULL_REQUEST_COMMENTS","GITHUB_LIST_ISSUE_COMMENTS_FOR_A_REPOSITORY"],
                "notion": ["NOTION_GET_ABOUT_ME", "NOTION_FETCH_BLOCK_CONTENTS", "NOTION_SEARCH_NOTION_PAGE", "NOTION_FETCH_NOTION_BLOCK"],
                "googledocs": ["GOOGLEDOCS_SEARCH_DOCUMENTS", "GOOGLEDOCS_GET_DOCUMENT_BY_ID"]
            }
            
            results = {}
            
            for app, tools in test_tools.items():
                results[app] = {}
                for tool in tools:
                    # Check if tool exists in available tools
                    available_tools = tools_result.get(f"{app}_tools", [])
                    exists = any(tool in available_tool for available_tool in available_tools)
                    results[app][tool] = {
                        "exists": exists,
                        "available": exists
                    }
            
            return {
                "success": True,
                "results": results,
                "all_available_tools": tools_result.get("all_tools", [])
            }
            
        except Exception as error:
            print(f"❌ Error testing tool availability: {str(error)}")
            return {
                "success": False,
                "error": str(error),
                "results": {}
            }

    def analyze_comprehensive_user_profile(self, user_id: str, pdf_content: str = "") -> Dict:
        """Comprehensive analysis combining profile analysis and writing style from Notion/PDF"""
        try:
            print(f"🎯 Starting comprehensive user profile analysis for {user_id}...")
            
            # Fetch user data
            notion_data = self.fetch_user_data_from_notion(user_id)
            
            analysis_result = {
                "user_id": user_id,
                "timestamp": datetime.now().isoformat(),
                "profile_analysis": {},
                "writing_style_analysis": {},
                "combined_personalization": {}
            }
            
            # 🔍 PART 1: PROFILE ANALYSIS
            print("\n" + "="*80)
            print("🎯 PROFILE ANALYSIS")
            print("="*80)
            
            profile_analysis = {
                "professional_background": {"role_type": "Not analyzed", "career_stage": "Not analyzed", "industry": "Not analyzed"},
                "technical_profile": {"skill_level": "Not analyzed"},
                "personality_indicators": {"communication_style": "Not analyzed"},
                "confidence_level": "Low"
            }
            analysis_result["profile_analysis"] = profile_analysis
            
            # 🔍 PART 2: WRITING STYLE ANALYSIS (Notion + PDF)
            print("\n" + "="*80)
            print("✍️ WRITING STYLE ANALYSIS (NOTION + PDF)")
            print("="*80)
            
            # Prepare data for writing style analysis
            writing_data = {
                "notion": {"data": notion_data.get("data", {}) if notion_data and notion_data.get("success") else {}}
            }
            
            writing_style_analysis = self.analyze_user_writing_style(writing_data, pdf_content)
            analysis_result["writing_style_analysis"] = writing_style_analysis
            
            # 🔍 PART 3: COMBINED PERSONALIZATION STRATEGY
            print("\n" + "="*80)
            print("🎯 COMBINED PERSONALIZATION STRATEGY")
            print("="*80)
            
            combined_analysis = self.create_combined_personalization_strategy(
                profile_analysis, 
                writing_style_analysis,
                pdf_content
            )
            analysis_result["combined_personalization"] = combined_analysis
            
            print(f"✅ Comprehensive analysis completed!")
            print(f"📊 Profile confidence: {profile_analysis.get('confidence_level', 'Unknown')}")
            print(f"✍️ Writing style confidence: {writing_style_analysis.get('confidence_level', 'Unknown')}")
            print(f"🎯 Combined strategy confidence: {combined_analysis.get('overall_confidence', 'Unknown')}")
            
            return analysis_result
            
        except Exception as error:
            print(f"❌ Error in comprehensive analysis: {str(error)}")
            return {
                "error": str(error),
                "analysis_completed": False,
                "timestamp": datetime.now().isoformat()
            }



    def calculate_profile_completeness(self, user_data: Dict) -> str:
        """Calculate how complete a user profile is"""
        completeness_score = 0
        total_fields = 3
        
        if user_data.get("notion", {}).get("data"): completeness_score += 1
        if user_data.get("pdf_content"): completeness_score += 1
        if user_data.get("email_template_context"): completeness_score += 1
        
        percentage = (completeness_score / total_fields) * 100
        
        if percentage >= 80: return "Very Complete"
        elif percentage >= 60: return "Good"
        elif percentage >= 40: return "Moderate"
        else: return "Limited"

    def create_combined_personalization_strategy(self, profile_analysis: Dict, writing_style_analysis: Dict, pdf_content: str = "") -> Dict:
        """Combine GitHub profile analysis and writing style analysis for ultimate personalization"""
        try:
            print(f"🎯 Creating combined personalization strategy...")
            
            # Combine insights from both analyses
            combined_prompt = f"""
🎯 COMPREHENSIVE COMBINED PERSONALIZATION STRATEGY

You have comprehensive analysis data about a person:

1. PROFESSIONAL PROFILE ANALYSIS:
{json.dumps(profile_analysis, indent=2)}

2. WRITING STYLE ANALYSIS (Notion/PDF):
{json.dumps(writing_style_analysis, indent=2)}

3. ADDITIONAL CONTEXT:
PDF Content Available: {"Yes" if pdf_content else "No"}
PDF Content Preview: {pdf_content[:200] + "..." if pdf_content and len(pdf_content) > 200 else pdf_content}

CREATE A COMPREHENSIVE PERSONALIZATION STRATEGY that intelligently combines:
- Their natural writing style and communication preferences
- Their personality traits and professional presentation
- Their preferred communication approach

OUTPUT FORMAT (JSON):
{{
    "recommended_tone": "professional/casual/technical/friendly based on their profile and writing style",
    "writing_style": "Detailed description of how they naturally write and communicate",
    "communication_approach": "How they prefer to structure and present information",
    "technical_depth": "high/medium/low based on their expertise and writing style",
    "formality_level": "very_formal/formal/casual/very_casual based on their role and style",
    "email_guidelines": {{
        "greeting_style": "How they prefer to greet people",
        "body_structure": "How they organize information",
        "closing_style": "How they prefer to end communications",
        "technical_language": "How technical the language should be",
        "detail_level": "How detailed explanations should be"
    }},
    "personalization_factors": {{
        "personality_match": "How their personality affects tone and approach",
        "writing_preferences": "How their writing style influences email structure"
    }},
    "email_composition_strategy": {{
        "opening_approach": "How to start emails for this person",
        "content_organization": "How to structure email content",
        "technical_references": "How to handle technical content",
        "closing_approach": "How to end emails appropriately",
        "call_to_action_style": "How to make requests or suggestions"
    }},
    "confidence_assessment": {{
        "writing_confidence": "High/Medium/Low based on writing sample quality",
        "combined_confidence": "High/Medium/Low overall strategy confidence"
    }},
    "overall_confidence": "High/Medium/Low",
    "strategy_basis": "What specific data supports this strategy",
    "key_insights": ["insight1", "insight2", "insight3"]
}}

Create the most effective and personalized communication strategy for this individual, considering their natural writing style and communication preferences.
"""
            
            # Use Gemini for combined strategy
            print("🧠 Using Gemini for combined personalization strategy...")
            model = genai.GenerativeModel('gemini-1.5-flash')
            response = model.generate_content(combined_prompt)
            
            # Parse response
            try:
                response_text = response.text
                json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                
                if json_match:
                    combined_strategy = json.loads(json_match.group())
                    
                    # Add metadata
                    combined_strategy["created_at"] = datetime.now().isoformat()
                    combined_strategy["profile_analysis_available"] = bool(profile_analysis.get("professional_background"))
                    combined_strategy["writing_analysis_available"] = bool(writing_style_analysis.get("writing_tone"))
                    combined_strategy["pdf_context_included"] = bool(pdf_content)
                    combined_strategy["analysis_sources"] = {
                        "github_profile": bool(profile_analysis.get("professional_background")),
                        "writing_samples": bool(writing_style_analysis.get("writing_tone")),
                        "pdf_content": bool(pdf_content)
                    }
                    
                    print(f"✅ Combined personalization strategy created")
                    print(f"🎯 Recommended tone: {combined_strategy.get('recommended_tone', 'Not defined')}")
                    print(f"📝 Writing style: {combined_strategy.get('writing_style', 'Not defined')}")
                    print(f"💬 Communication approach: {combined_strategy.get('communication_approach', 'Not defined')}")
                    print(f"🛠️ Technical depth: {combined_strategy.get('technical_depth', 'Not defined')}")
                    print(f"📧 Email guidelines: {combined_strategy.get('email_guidelines', {}).get('greeting_style', 'Not defined')}")
                    
                    return combined_strategy
                else:
                    raise ValueError("No valid JSON found in response")
                    
            except (json.JSONDecodeError, ValueError) as e:
                print(f"⚠️ Failed to parse combined strategy response: {str(e)}")
                return {
                    "strategy_created": False,
                    "error": f"Failed to parse strategy: {str(e)}",
                    "overall_confidence": "Low",
                    "raw_response": response_text
                }
                
        except Exception as error:
            print(f"❌ Error creating combined strategy: {str(error)}")
            return {
                "strategy_created": False,
                "error": str(error),
                "overall_confidence": "Low"
            }

# Initialize SaaS manager
saas_manager = ComposioSaaSManager()

# Flask Routes

@app.route('/')
def index():
    """Main dashboard"""
    return render_template('dashboard.html')

@app.route('/api/user/<user_id>/connections', methods=['GET', 'OPTIONS'])
def get_user_connections(user_id):
    """API endpoint to get user connections overview"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    overview = saas_manager.get_user_connections_overview(user_id)
    return jsonify(overview)

@app.route('/api/user/<user_id>/connect/<app_name>', methods=['POST', 'OPTIONS'])
def connect_app(user_id, app_name):
    """API endpoint to initiate app connection"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    if app_name.lower() not in CONFIG["SUPPORTED_APPS"]:
        return jsonify({
            "success": False,
            "error": f"App {app_name} not supported"
        }), 400
    
    connection_result = saas_manager.create_user_connection(user_id, app_name)
    return jsonify(connection_result)

@app.route('/api/user/<user_id>/disconnect/<app_name>', methods=['POST', 'OPTIONS'])
def disconnect_app(user_id, app_name):
    """API endpoint to disconnect an app"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    if app_name.lower() not in CONFIG["SUPPORTED_APPS"]:
        return jsonify({
            "success": False,
            "error": f"App {app_name} not supported"
        }), 400
    
    try:
        # For now, just return success since Composio doesn't have a direct disconnect
        # The connection will expire naturally or user can revoke access from Composio dashboard
        return jsonify({
            "success": True,
            "message": f"Disconnection request processed for {app_name}",
            "note": "To fully disconnect, visit https://app.composio.dev and revoke access"
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route('/connect/<user_id>/<app_name>')
def direct_connect(user_id, app_name):
    """Direct connect route - redirects immediately to OAuth"""
    if app_name.lower() not in CONFIG["SUPPORTED_APPS"]:
        flash(f"App {app_name} not supported", "error")
        return redirect(url_for('user_dashboard', user_id=user_id))
    
    connection_result = saas_manager.create_user_connection(user_id, app_name)
    
    if connection_result["success"]:
        # Direct redirect to OAuth URL
        return redirect(connection_result["redirect_url"])
    else:
        flash(f"Failed to connect {app_name}: {connection_result['error']}", "error")
        return redirect(url_for('user_dashboard', user_id=user_id))

@app.route('/api/user/<user_id>/status/<app_name>', methods=['GET', 'OPTIONS'])
def check_app_status(user_id, app_name):
    """API endpoint to check specific app connection status"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    status = saas_manager.check_connection_status(user_id, app_name)
    return jsonify(status)

@app.route('/api/user/<user_id>/refresh', methods=['POST', 'OPTIONS'])
def force_refresh_all(user_id):
    """Force refresh all connections for debugging"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    try:
        print(f"🔄 Force refreshing all connections for user {user_id}")
        
        # Get fresh overview
        overview = saas_manager.get_user_connections_overview(user_id)
        
        # Also try to get tools to double-check connections
        tools_result = saas_manager.get_authenticated_tools(user_id, CONFIG["SUPPORTED_APPS"])
        
        print(f"📊 Refresh result: {overview['connected_apps']}/{overview['total_apps']} apps connected")
        print(f"🛠️ Tools available: {tools_result.get('tool_count', 0)}")
        
        return jsonify({
            "success": True,
            "overview": overview,
            "tools": tools_result,
            "message": f"Refreshed {overview['connected_apps']} connections"
        })
        
    except Exception as error:
        print(f"❌ Force refresh failed: {str(error)}")
        return jsonify({
            "success": False,
            "error": str(error)
        }), 500

@app.route('/api/debug/config')
def debug_config():
    """Debug endpoint to check current config"""
    return jsonify({
        "auth_config_ids": CONFIG["AUTH_CONFIG_IDS"],
        "supported_apps": CONFIG["SUPPORTED_APPS"],
        "timestamp": datetime.now().isoformat(),
        "note": "If you updated config, restart server to reload!"
    })

@app.route('/api/debug/test-auth/<app_name>')
def test_auth_config(app_name):
    """Test auth config for specific app"""
    auth_config_id = CONFIG["AUTH_CONFIG_IDS"].get(app_name.lower())
    
    return jsonify({
        "app_name": app_name,
        "searched_key": app_name.lower(),
        "found_auth_config_id": auth_config_id,
        "all_available_configs": CONFIG["AUTH_CONFIG_IDS"],
        "config_exists": bool(auth_config_id),
        "recommendation": "Restart server if you just updated the config file!"
    })

@app.route('/api/user/<user_id>/tools')
def get_user_tools(user_id):
    """API endpoint to get authenticated tools for user"""
    tools_result = saas_manager.get_authenticated_tools(user_id, CONFIG["SUPPORTED_APPS"])
    return jsonify(tools_result)

@app.route('/api/user/<user_id>/list-tools')
def list_all_tools(user_id):
    """API endpoint to list all available tools for debugging"""
    tools_result = saas_manager.list_available_tools(user_id)
    return jsonify(tools_result)

@app.route('/api/user/<user_id>/execute', methods=['POST'])
def execute_tool(user_id):
    """API endpoint to execute tool action"""
    data = request.get_json()
    
    if not data or 'tool_name' not in data:
        return jsonify({
            "success": False,
            "error": "tool_name required"
        }), 400
    
    tool_name = data['tool_name']
    parameters = data.get('parameters', {})
    
    result = saas_manager.execute_tool_action(user_id, tool_name, parameters)
    return jsonify(result)



from routes import create_api_blueprint
api_bp = create_api_blueprint(saas_manager, node_send_email)
app.register_blueprint(api_bp)

@app.route('/api/user/<user_id>/fetch-notion-data', methods=['GET', 'OPTIONS'])
def fetch_notion_data(user_id):
    """API endpoint to fetch Notion user data"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    result = saas_manager.fetch_user_data_from_notion(user_id)
    return jsonify(result)

@app.route('/api/user/<user_id>/fetch-notion-page-content/<page_id>')
def fetch_notion_page_content_endpoint(user_id, page_id):
    """API endpoint to fetch detailed content from a specific Notion page"""
    try:
        # Check if Notion is connected
        notion_status = saas_manager.check_connection_status(user_id, "notion")
        if not notion_status.get("connected"):
            return jsonify({
                "success": False,
                "error": "Notion not connected"
            })
        
        # Fetch page content using the helper function
        content_result = fetch_notion_page_content(saas_manager.composio, user_id, page_id)
        
        return jsonify({
            "success": True,
            "page_id": page_id,
            "content": content_result["content"],
            "blocks_count": content_result["blocks_count"],
            "raw_blocks": content_result["raw_blocks"]
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        })

@app.route('/api/user/<user_id>/upload-pdf', methods=['POST'])
def upload_and_analyze_pdf(user_id):
    """API endpoint to upload PDF and analyze content"""
    try:
        print(f"📄 PDF upload request for user {user_id}")
        
        # Get PDF data from request
        data = request.get_json()
        if not data or 'pdf_data' not in data:
            return jsonify({
                "success": False,
                "error": "PDF data required in request body"
            }), 400
        
        pdf_data = data['pdf_data']
        
        # Step 1: Extract text from PDF
        print(f"📄 Step 1: Extracting text from PDF...")
        extraction_result = saas_manager.extract_text_from_pdf(pdf_data)
        
        if not extraction_result["success"]:
            return jsonify({
                "success": False,
                "error": f"PDF text extraction failed: {extraction_result['error']}",
                "extraction": extraction_result
            }), 400
        
        extracted_text = extraction_result["extracted_text"]
        word_count = extraction_result["word_count"]
        page_count = extraction_result["page_count"]
        
        print(f"✅ Text extraction successful: {word_count} words from {page_count} pages")
        
        # Step 2: Analyze PDF content with Gemini
        print(f"🧠 Step 2: Analyzing PDF content with Gemini...")
        analysis_result = saas_manager.analyze_pdf_content_with_gemini(extracted_text)
        
        if not analysis_result["success"]:
            return jsonify({
                "success": False,
                "error": f"PDF analysis failed: {analysis_result['error']}",
                "extraction": extraction_result
            }), 400
        
        # Step 3: Get comprehensive analysis including PDF
        print(f"🔍 Step 3: Getting comprehensive analysis with PDF context...")
        comprehensive_analysis = saas_manager.analyze_comprehensive_user_profile(
            user_id, 
            pdf_content=extracted_text
        )
        
        return jsonify({
            "success": True,
            "pdf_extraction": {
                "word_count": word_count,
                "page_count": page_count,
                "text_preview": extraction_result["text_preview"],
                "extraction_success": True
            },
            "pdf_analysis": analysis_result["analysis"],
            "comprehensive_analysis": comprehensive_analysis,
            "message": f"PDF analyzed successfully: {word_count} words from {page_count} pages"
        })
        
    except Exception as error:
        print(f"❌ Error in PDF upload and analysis: {str(error)}")
        return jsonify({
            "success": False,
            "error": str(error)
        }), 500

@app.route('/api/user/<user_id>/test-tools')
def test_tools(user_id):
    """API endpoint to test tool availability"""
    result = saas_manager.test_tool_availability(user_id)
    return jsonify(result)

@app.route('/api/user/<user_id>/test-notion-block-fetch/<page_id>')
def test_notion_block_fetch(user_id, page_id):
    """Test endpoint to debug NOTION_FETCH_BLOCK_CONTENTS tool"""
    try:
        print(f"🧪 TESTING: NOTION_FETCH_BLOCK_CONTENTS tool with page_id: {page_id}")
        
        # Test the tool directly
        result = saas_manager.composio.tools.execute(
            slug="NOTION_FETCH_BLOCK_CONTENTS",
            user_id=user_id,
            arguments={"block_id": page_id}
        )
        
        print(f"✅ Tool executed successfully")
        print(f"🔍 Result type: {type(result)}")
        print(f"🔍 Result keys: {list(result.keys()) if isinstance(result, dict) else 'Not a dict'}")
        
        return jsonify({
            "success": True,
            "tool": "NOTION_FETCH_BLOCK_CONTENTS",
            "page_id": page_id,
            "result_type": str(type(result)),
            "result_keys": list(result.keys()) if isinstance(result, dict) else None,
            "result_sample": result if isinstance(result, dict) else str(result)[:500]
        })
        
    except Exception as e:
        print(f"❌ Tool test failed: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e),
            "tool": "NOTION_FETCH_BLOCK_CONTENTS",
            "page_id": page_id
        })

@app.route('/api/user/<user_id>/test-notion-two-step')
def test_notion_two_step_process(user_id):
    """Test the complete two-step process: search pages → fetch content"""
    try:
        print(f"🧪 TESTING: Complete two-step Notion content extraction")
        
        # STEP 1: Search for Notion pages to get page IDs
        print(f"📋 STEP 1: Searching for Notion pages...")
        search_result = saas_manager.composio.tools.execute(
            slug="NOTION_SEARCH_NOTION_PAGE",
            user_id=user_id,
            arguments={
                "query": "",  # Empty query to get all pages
                "page_size": 5
            }
        )
        
        page_ids = []
        if search_result and isinstance(search_result, dict):
            results = search_result.get('data', {}).get('response_data', {}).get('results', [])
            page_ids = [page.get('id') for page in results if page.get('id')]
            print(f"✅ Found {len(page_ids)} page IDs: {page_ids}")
        
        if not page_ids:
            return jsonify({
                "success": False,
                "error": "No page IDs found in search results",
                "search_result": search_result
            })
        
        # STEP 2: Fetch block contents for each page ID
        print(f"📋 STEP 2: Fetching block contents for each page...")
        extracted_content = []
        
        for i, page_id in enumerate(page_ids[:3]):  # Test first 3 pages
            print(f"🔍 Fetching content for page {i+1}: {page_id}")
            
            try:
                content_result = saas_manager.composio.tools.execute(
                    slug="NOTION_FETCH_BLOCK_CONTENTS",
                    user_id=user_id,
                    arguments={"block_id": page_id}
                )
                
                # Extract text content using the correct structure
                text_content = ""
                if content_result.get('data', {}).get('block_child_data'):
                    blocks = content_result['data']['block_child_data']
                    if isinstance(blocks, list):
                        for block in blocks:
                            if "plain_text" in block:
                                text_content += block["plain_text"] + "\n"
                            elif block.get("type") in block and isinstance(block[block.get("type")], dict):
                                block_content = block[block.get("type")]
                                if "rich_text" in block_content:
                                    for text_item in block_content["rich_text"]:
                                        if "plain_text" in text_item:
                                            text_content += text_item["plain_text"] + "\n"
                
                extracted_content.append({
                    "page_id": page_id,
                    "page_number": i + 1,
                    "content_length": len(text_content),
                    "content_preview": text_content[:200] + "..." if len(text_content) > 200 else text_content,
                    "success": len(text_content) > 0
                })
                
                print(f"✅ Page {i+1}: Extracted {len(text_content)} characters")
                
            except Exception as page_error:
                print(f"⚠️ Page {i+1} failed: {str(page_error)}")
                extracted_content.append({
                    "page_id": page_id,
                    "page_number": i + 1,
                    "error": str(page_error),
                    "success": False
                })
        
        return jsonify({
            "success": True,
            "total_pages_found": len(page_ids),
            "pages_processed": len(extracted_content),
            "extracted_content": extracted_content,
            "summary": {
                "successful_extractions": len([c for c in extracted_content if c.get("success")]),
                "failed_extractions": len([c for c in extracted_content if not c.get("success")]),
                "total_characters": sum([c.get("content_length", 0) for c in extracted_content])
            }
        })
        
    except Exception as e:
        print(f"❌ Two-step test failed: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e),
            "step": "search_pages"
        })



def extract_notion_page_title(page):
    """Extract title from Notion page object"""
    try:
        if page.get("properties", {}).get("title", {}).get("title"):
            title_array = page["properties"]["title"]["title"]
            if title_array and len(title_array) > 0:
                return title_array[0].get("plain_text", "Untitled")
        elif page.get("properties", {}).get("Name", {}).get("title"):
            title_array = page["properties"]["Name"]["title"]
            if title_array and len(title_array) > 0:
                return title_array[0].get("plain_text", "Untitled")
        elif page.get("title"):
            return page.get("title")
        else:
            return "Untitled"
    except Exception as e:
        return "Untitled"

def fetch_notion_page_content(composio_instance, user_id: str, page_id: str):
    """Fetch actual text content from a Notion page using NOTION_FETCH_BLOCK_CONTENTS"""
    try:
        print(f"🔍 Fetching block contents for page ID: {page_id}")
        
        # STEP 1: Fetch block contents using NOTION_FETCH_BLOCK_CONTENTS
        blocks_result = None
        try:
            print(f"🔄 Calling NOTION_FETCH_BLOCK_CONTENTS with block_id: {page_id}")
            print(f"🔍 Tool arguments: {{'block_id': '{page_id}'}}")
            
            # Test if the tool is available and working
            print(f"🔍 Testing NOTION_FETCH_BLOCK_CONTENTS tool availability...")
            
            # Try different argument formats if the first one fails
            try:
                blocks_result = composio_instance.tools.execute(
                    slug="NOTION_FETCH_BLOCK_CONTENTS",
                    user_id=user_id,
                    arguments={"block_id": page_id}
                )
                print(f"✅ First attempt successful")
            except Exception as first_error:
                print(f"⚠️ First attempt failed: {str(first_error)}")
                print(f"🔄 Trying alternative argument format...")
                try:
                    # Try without quotes around block_id
                    blocks_result = composio_instance.tools.execute(
                        slug="NOTION_FETCH_BLOCK_CONTENTS",
                        user_id=user_id,
                        arguments={"block_id": page_id}
                    )
                    print(f"✅ Alternative format successful")
                except Exception as second_error:
                    print(f"⚠️ Alternative format also failed: {str(second_error)}")
                    print(f"🔍 Both attempts failed. Tool might not be working correctly.")
                    raise second_error
            
            print(f"✅ NOTION_FETCH_BLOCK_CONTENTS executed successfully")
            
        except Exception as block_error:
            print(f"⚠️ NOTION_FETCH_BLOCK_CONTENTS failed: {str(block_error)}")
            print(f"🔍 Error details: {type(block_error).__name__}")
            blocks_result = None
        
        # Only proceed if we have a valid result
        if blocks_result is not None:
            print(f"🔍 Raw response structure: {list(blocks_result.keys()) if isinstance(blocks_result, dict) else 'Not a dict'}")
            
            # DEBUG: Show the complete response structure
            if isinstance(blocks_result, dict):
                print(f"🔍 Full response keys: {list(blocks_result.keys())}")
                if 'data' in blocks_result:
                    data_keys = list(blocks_result['data'].keys()) if isinstance(blocks_result['data'], dict) else 'Not a dict'
                    print(f"🔍 Data keys: {data_keys}")
                    if 'response_data' in blocks_result['data']:
                        response_keys = list(blocks_result['data']['response_data'].keys()) if isinstance(blocks_result['data']['response_data'], dict) else 'Not a dict'
                        print(f"🔍 Response data keys: {response_keys}")
                
                # Check if there's an error in the response
                if 'error' in blocks_result:
                    print(f"⚠️ ERROR in response: {blocks_result['error']}")
                if 'message' in blocks_result:
                    print(f"⚠️ MESSAGE in response: {blocks_result['message']}")
                if 'status' in blocks_result:
                    print(f"⚠️ STATUS in response: {blocks_result['status']}")
            else:
                print(f"🔍 Response is not a dict, type: {type(blocks_result)}")
                print(f"🔍 Response value: {blocks_result}")
            
            # Check if we got blocks - try multiple response structures
            blocks = None
            
            # CORRECT STRUCTURE: Try data.block_child_data (from your debug output)
            if blocks_result.get('data', {}).get('block_child_data'):
                block_child_data = blocks_result.get('data', {}).get('block_child_data')
                print(f"✅ Found block_child_data structure: {type(block_child_data)}")
                
                # Check if block_child_data is a list or has results
                if isinstance(block_child_data, list):
                    blocks = block_child_data
                    print(f"✅ Found blocks in structure: data.block_child_data (list)")
                elif isinstance(block_child_data, dict) and block_child_data.get('results'):
                    blocks = block_child_data.get('results')
                    print(f"✅ Found blocks in structure: data.block_child_data.results")
                else:
                    print(f"🔍 block_child_data structure: {list(block_child_data.keys()) if isinstance(block_child_data, dict) else 'Not a dict'}")
            
            # Try the expected structure (fallback)
            elif blocks_result.get('data', {}).get('response_data', {}).get('results'):
                blocks = blocks_result.get('data', {}).get('response_data', {}).get('results')
                print(f"✅ Found blocks in expected structure: data.response_data.results")
            # Try alternative structure
            elif blocks_result.get('results'):
                blocks = blocks_result.get('results')
                print(f"✅ Found blocks in alternative structure: results")
            # Try direct response
            elif isinstance(blocks_result, list):
                blocks = blocks_result
                print(f"✅ Found blocks in direct list structure")
            # Try other possible structures
            elif blocks_result.get('data', {}).get('results'):
                blocks = blocks_result.get('data', {}).get('results')
                print(f"✅ Found blocks in structure: data.results")
            elif blocks_result.get('response_data', {}).get('results'):
                blocks = blocks_result.get('response_data', {}).get('results')
                print(f"✅ Found blocks in structure: response_data.results")
            else:
                print(f"⚠️ No blocks found in any expected structure")
                print(f"🔍 Available structures in response:")
                print(f"   Top level: {list(blocks_result.keys()) if isinstance(blocks_result, dict) else 'Not a dict'}")
                if isinstance(blocks_result, dict) and 'data' in blocks_result:
                    print(f"   Data level: {list(blocks_result['data'].keys()) if isinstance(blocks_result['data'], dict) else 'Not a dict'}")
                    # Show the actual block_child_data content
                    if 'block_child_data' in blocks_result['data']:
                        block_child_data = blocks_result['data']['block_child_data']
                        print(f"   block_child_data type: {type(block_child_data)}")
                        if isinstance(block_child_data, dict):
                            print(f"   block_child_data keys: {list(block_child_data.keys())}")
                        elif isinstance(block_child_data, list):
                            print(f"   block_child_data length: {len(block_child_data)}")
                            if len(block_child_data) > 0:
                                print(f"   First item keys: {list(block_child_data[0].keys()) if isinstance(block_child_data[0], dict) else 'Not a dict'}")
                        print(f"   block_child_data sample: {str(block_child_data)[:200]}...")
            
            if blocks and len(blocks) > 0:
                print(f"🔍 DEBUG: Found {len(blocks)} blocks, analyzing content types...")
                print(f"🔍 First block sample: {blocks[0] if blocks else 'No blocks'}")
                
                # Extract plain text from each block if available
                content = []
                block_types = []
                
                for i, block in enumerate(blocks):
                    block_type = block.get("type", "unknown")
                    block_types.append(block_type)
                    
                    print(f"   Block {i+1} ({block_type}) keys: {list(block.keys())}")
                    print(f"   Block {i+1} full content: {block}")
                    
                    # Try multiple ways to extract text content
                    text_found = False
                    
                    # Method 1: plain_text (most common)
                    if "plain_text" in block:
                        text = block["plain_text"]
                        if text and len(text.strip()) > 0:
                            content.append(text)
                            print(f"   Block {i+1} ({block_type}): plain_text - {len(text)} chars")
                            text_found = True
                    
                    # Method 2: Check for block-type specific content (paragraph, heading, etc.)
                    elif block_type in block and isinstance(block[block_type], dict):
                        block_content = block[block_type]
                        
                        # Check for rich_text in the block type
                        if "rich_text" in block_content and isinstance(block_content["rich_text"], list):
                            for j, text_item in enumerate(block_content["rich_text"]):
                                if "plain_text" in text_item:
                                    text = text_item["plain_text"]
                                    if text and len(text.strip()) > 0:
                                        content.append(text)
                                        print(f"   Block {i+1} ({block_type}): {block_type}.rich_text[{j}] - {len(text)} chars")
                                        text_found = True
                        
                        # Check for text content in the block type
                        elif "text" in block_content:
                            text = str(block_content["text"])
                            if text and len(text.strip()) > 0:
                                content.append(text)
                                print(f"   Block {i+1} ({block_type}): {block_type}.text - {len(text)} chars")
                                text_found = True
                    
                    # Method 3: rich_text array at top level
                    elif "rich_text" in block and isinstance(block["rich_text"], list):
                        for j, text_item in enumerate(block["rich_text"]):
                            if "plain_text" in text_item:
                                text = text_item["plain_text"]
                                if text and len(text.strip()) > 0:
                                    content.append(text)
                                    print(f"   Block {i+1} ({block_type}) rich_text[{j}]: {len(text)} chars")
                                    text_found = True
                    
                    # Method 4: text.content structure
                    elif "text" in block and "content" in block["text"]:
                        text = block["text"]["content"]
                        if text and len(text.strip()) > 0:
                            content.append(text)
                            print(f"   Block {i+1} ({block_type}): text.content - {len(text)} chars")
                            text_found = True
                    
                    # Method 5: Check for other text fields
                    elif "content" in block:
                        text = str(block["content"])
                        if text and len(text.strip()) > 0:
                            content.append(text)
                            print(f"   Block {i+1} ({block_type}): content - {len(text)} chars")
                            text_found = True
                    
                    if not text_found:
                        print(f"   Block {i+1} ({block_type}): No text content found in keys: {list(block.keys())}")
                        # Show more details about the block structure for debugging
                        if block_type in block and isinstance(block[block_type], dict):
                            print(f"      {block_type} keys: {list(block[block_type].keys())}")
                
                final_content = "\n".join(content) if content else "No content found"
                print(f"📝 Total extracted content: {len(final_content)} characters")
                print(f"🔧 Block types found: {list(set(block_types))}")
                
                if final_content != "No content found":
                    return {
                        "success": True,
                        "content": final_content,
                        "raw_blocks": blocks_result,
                        "blocks_count": len(blocks),
                        "content_type": "block_contents"
                    }
                else:
                    print(f"⚠️ No text content extracted from blocks, trying fallback...")
        
        # STEP 2: Fallback - Try to get page properties if block contents failed
        print(f"🔄 FALLBACK: Trying to extract content from page properties...")
        try:
            # Try to get page details using search
            page_result = composio_instance.tools.execute(
                slug="NOTION_SEARCH_NOTION_PAGE",
                user_id=user_id,
                arguments={
                    "query": "",  # Empty query to get all pages
                    "page_size": 100
                }
            )
            
            # Find the specific page by ID
            if page_result and isinstance(page_result, dict):
                results = page_result.get('data', {}).get('response_data', {}).get('results', [])
                for page in results:
                    if page.get('id') == page_id:
                        # Extract content from page properties
                        content = extract_content_from_page_properties(page)
                        print(f"📝 Fallback: Extracted {len(content)} chars from page properties")
                        return {
                            "success": True,
                            "content": content,
                            "raw_blocks": page_result,
                            "blocks_count": 1,  # Count as 1 property-based content
                            "content_type": "page_properties"
                        }
            
            print(f"⚠️ Page not found in search results for ID: {page_id}")
            return {
                "success": False,
                "content": "Page not found in search results",
                "raw_blocks": None,
                "blocks_count": 0,
                "content_type": "not_found"
            }
            
        except Exception as search_error:
            print(f"⚠️ Page search fallback failed: {str(search_error)}")
            return {
                "success": False,
                "content": f"Error fetching page: {str(search_error)}",
                "raw_blocks": None,
                "blocks_count": 0,
                "content_type": "error"
            }
            
    except Exception as e:
        print(f"❌ Unexpected error in fetch_notion_page_content: {str(e)}")
        return {
            "success": False,
            "content": f"Error fetching content: {str(e)}",
            "raw_blocks": None,
            "blocks_count": 0,
            "content_type": "error"
        }

def extract_content_from_page_properties(page):
    """Extract text content from Notion page properties"""
    content_parts = []
    
    try:
        properties = page.get('properties', {})
        
        # Extract title
        if 'title' in properties:
            title_prop = properties['title']
            if title_prop.get('title'):
                for title_item in title_prop['title']:
                    if title_item.get('plain_text'):
                        content_parts.append(f"Title: {title_item['plain_text']}")
        
        # Extract rich text properties
        for prop_name, prop_value in properties.items():
            if prop_value.get('type') == 'rich_text' and prop_value.get('rich_text'):
                text_content = []
                for text_item in prop_value['rich_text']:
                    if text_item.get('plain_text'):
                        text_content.append(text_item['plain_text'])
                if text_content:
                    content_parts.append(f"{prop_name}: {' '.join(text_content)}")
            
            # Extract text properties
            elif prop_value.get('type') == 'text' and prop_value.get('text'):
                text_content = []
                for text_item in prop_value['text']:
                    if text_item.get('plain_text'):
                        text_content.append(text_item['plain_text'])
                if text_content:
                    content_parts.append(f"{prop_name}: {' '.join(text_content)}")
            
            # Extract select properties
            elif prop_value.get('type') == 'select' and prop_value.get('select'):
                select_value = prop_value['select'].get('name', '')
                if select_value:
                    content_parts.append(f"{prop_name}: {select_value}")
            
            # Extract multi-select properties
            elif prop_value.get('type') == 'multi_select' and prop_value.get('multi_select'):
                select_values = [item.get('name', '') for item in prop_value['multi_select']]
                if select_values:
                    content_parts.append(f"{prop_name}: {', '.join(select_values)}")
            
            # Extract date properties
            elif prop_value.get('type') == 'date' and prop_value.get('date'):
                date_value = prop_value['date']
                if date_value.get('start'):
                    content_parts.append(f"{prop_name}: {date_value['start']}")
        
        # Extract people properties
        for prop_name, prop_value in properties.items():
            if prop_value.get('type') == 'people' and prop_value.get('people'):
                people_names = []
                for person in prop_value['people']:
                    if person.get('name'):
                        people_names.append(person['name'])
                if people_names:
                    content_parts.append(f"{prop_name}: {', '.join(people_names)}")
        
        return "\n".join(content_parts) if content_parts else "No content found in properties"
        
    except Exception as e:
        return f"Error extracting properties: {str(e)}"

@app.route('/api/user/<user_id>/context-analysis')
def get_context_analysis(user_id):
    """API endpoint to get detailed context analysis for user"""
    try:
        print(f"🔍 Getting context analysis for user {user_id}...")
        
        # Fetch user data from connected platforms
        notion_data = saas_manager.fetch_user_data_from_notion(user_id)
        
        # Create detailed context analysis
        context_analysis = {
            "user_id": user_id,
            "timestamp": datetime.now().isoformat(),
            "notion_context": {
                "connected": notion_data.get("success", False),
                "user_data": notion_data.get("data", {}).get("user", {}),
                "pages": notion_data.get("data", {}).get("pages", {}),
                "databases": notion_data.get("data", {}).get("databases", {}),
                "error": notion_data.get("error") if not notion_data.get("success") else None
            }
        }
        
        # Calculate summary statistics
        total_sources = 0
        if notion_data.get("success"): total_sources += 1
        
        context_quality = "High" if total_sources >= 1 else "Low"
        
        context_analysis["summary"] = {
            "total_context_sources": total_sources,
            "context_quality": context_quality,
            "available_for_personalization": total_sources > 0
        }
        
        # FIXED: Get Gemini writing style analysis
        print(f"🧠 Getting Gemini writing style analysis for user {user_id}...")
        try:
            # Prepare user data for analysis with correct structure
            user_data_for_analysis = {
                "notion": {
                    "data": {
                        "pages": notion_data.get("data", {}).get("pages", {}),
                        "databases": notion_data.get("data", {}).get("databases", {}),
                        "user": notion_data.get("data", {}).get("user", {})
                    }
                }
            }
            
            # ENHANCED: Fetch detailed Notion page content using child blocks
            detailed_notion_pages = []
            if notion_data.get("success") and notion_data.get("data", {}).get("pages", {}).get("data", {}).get("response_data", {}).get("results"):
                print(f"📋 Fetching detailed content for Notion pages using child blocks...")
                pages_results = notion_data["data"]["pages"]["data"]["response_data"]["results"]
                
                for i, page in enumerate(pages_results[:5]):  # First 5 pages
                    try:
                        page_id = page.get("id")
                        page_title = extract_notion_page_title(page)
                        
                        # Fetch detailed page content using child blocks
                        if page_id:
                            print(f"🔍 Fetching content for page: {page_title} (ID: {page_id})")
                            try:
                                # Use the helper function to fetch page content
                                content_result = fetch_notion_page_content(saas_manager.composio, user_id, page_id)
                                
                                detailed_notion_pages.append({
                                    "title": page_title,
                                    "id": page_id,
                                    "url": page.get("url", ""),
                                    "content": content_result["content"],
                                    "raw_blocks": content_result["raw_blocks"],
                                    "blocks_count": content_result["blocks_count"],
                                    "content_type": content_result.get("content_type", "unknown"),
                                    "properties": page.get("properties", {}),
                                    "created_time": page.get("created_time", ""),
                                    "last_edited_time": page.get("last_edited_time", "")
                                })
                                print(f"✅ Detailed content fetched for: {page_title} - Content length: {len(content_result['content'])} chars, Blocks: {content_result['blocks_count']}, Type: {content_result.get('content_type', 'unknown')}")
                                    
                            except Exception as content_error:
                                print(f"⚠️ Error fetching content for page {page_title}: {str(content_error)}")
                                # Add basic page info if content fetch fails
                                detailed_notion_pages.append({
                                    "title": page_title,
                                    "id": page_id,
                                    "url": page.get("url", ""),
                                    "content": f"Error fetching content: {str(content_error)}",
                                    "properties": page.get("properties", {}),
                                    "created_time": page.get("created_time", ""),
                                    "last_edited_time": page.get("last_edited_time", "")
                                })
                        else:
                            print(f"⚠️ No page ID found for page: {page_title}")
                            
                    except Exception as page_error:
                        print(f"⚠️ Error processing page {i+1}: {str(page_error)}")
                        continue
            
            # Add detailed pages to context analysis
            context_analysis["detailed_notion_pages"] = detailed_notion_pages
            
            # Also add detailed content to notion_context
            if notion_data.get("success"):
                notion_data["data"]["detailed_pages_content"] = detailed_notion_pages
                context_analysis["notion_context"]["detailed_pages_content"] = detailed_notion_pages
            
            # DEBUG: Print what's being sent for analysis
            print(f"🔍 DEBUG: User data structure for writing style analysis:")
            print(f"   GitHub user data: {bool(user_data_for_analysis['github']['data']['user'])}")
            print(f"   GitHub repositories: {bool(user_data_for_analysis['github']['data']['repositories'])}")
            print(f"   Notion pages: {bool(user_data_for_analysis['notion']['data']['pages'])}")
            print(f"   Notion databases: {bool(user_data_for_analysis['notion']['data']['databases'])}")
            print(f"   Google Docs documents: {bool(user_data_for_analysis['googledocs']['data']['documents'])}")
            print(f"   Detailed Notion pages fetched: {len(detailed_notion_pages)}")
            
            # Get writing style analysis from Gemini
            writing_style_analysis = saas_manager.analyze_user_writing_style(user_data_for_analysis)
            context_analysis["writing_style_analysis"] = writing_style_analysis
            
            print(f"✅ Gemini writing style analysis completed")
            print(f"📊 Analysis confidence: {writing_style_analysis.get('confidence_level', 'Unknown')}")
            print(f"🎯 Writing tone: {writing_style_analysis.get('writing_tone', 'Not analyzed')}")
            print(f"📝 Vocabulary style: {writing_style_analysis.get('vocabulary_style', 'Not analyzed')}")
            
        except Exception as analysis_error:
            print(f"⚠️ Error getting writing style analysis: {str(analysis_error)}")
            import traceback
            traceback.print_exc()
            context_analysis["writing_style_analysis"] = {
                "error": str(analysis_error),
                "writing_style_detected": False,
                "confidence_level": "Low"
            }
        
        # FIXED: Include raw JSON data for debugging
        context_analysis["raw_data"] = {
            "notion_raw": notion_data
        }
        
        # FIXED: Include detailed analysis breakdown
        context_analysis["detailed_analysis"] = {
            "notion_analysis": {
                "has_user_data": bool(notion_data.get("data", {}).get("user")),
                "has_pages": bool(notion_data.get("data", {}).get("pages")),
                "has_databases": bool(notion_data.get("data", {}).get("databases")),
                "page_count": len(notion_data.get("data", {}).get("pages", {}).get("data", {}).get("response_data", {}).get("results", [])) if notion_data.get("data", {}).get("pages", {}).get("data", {}).get("response_data", {}).get("results") else 0
            }
        }
        
        print(f"✅ Context analysis completed for user {user_id}")
        print(f"📊 Total sources: {total_sources}")
        print(f"🎯 Context quality: {context_quality}")
        
        # ENHANCED: Get comprehensive personalized analysis
        print(f"🎯 Getting comprehensive personalized analysis for user {user_id}...")
        try:
            # Get comprehensive analysis (GitHub profile + Writing style from Notion/PDF)
            comprehensive_analysis = saas_manager.analyze_comprehensive_user_profile(user_id)
            
            # Add all analysis components to context
            context_analysis["profile_analysis"] = comprehensive_analysis.get("profile_analysis", {})
            context_analysis["writing_style_analysis"] = comprehensive_analysis.get("writing_style_analysis", {})
            context_analysis["combined_personalization"] = comprehensive_analysis.get("combined_personalization", {})
            
            print(f"✅ Comprehensive analysis completed")
            
            # Log analysis results
            profile_confidence = comprehensive_analysis.get("profile_analysis", {}).get("confidence_level", "Unknown")
            writing_confidence = comprehensive_analysis.get("writing_style_analysis", {}).get("confidence_level", "Unknown")
            combined_confidence = comprehensive_analysis.get("combined_personalization", {}).get("overall_confidence", "Unknown")
            
            print(f"📊 Profile analysis confidence: {profile_confidence}")
            print(f"✍️ Writing style confidence: {writing_confidence}")
            print(f"🎯 Combined strategy confidence: {combined_confidence}")
            
            # Display key insights
            if comprehensive_analysis.get("profile_analysis", {}).get("personality_traits"):
                personality = comprehensive_analysis["profile_analysis"]["personality_traits"]
                print(f"👤 Professional demeanor: {personality.get('professional_demeanor', 'Not analyzed')}")
            
            if comprehensive_analysis.get("profile_analysis", {}).get("technical_profile"):
                tech_profile = comprehensive_analysis["profile_analysis"]["technical_profile"]
                print(f"💼 Primary skills: {', '.join(tech_profile.get('primary_skills', []))}")
                print(f"🎯 Experience level: {tech_profile.get('experience_level', 'Unknown')}")
            
            if comprehensive_analysis.get("combined_personalization", {}).get("personalization_strategy"):
                strategy = comprehensive_analysis["combined_personalization"]["personalization_strategy"]
                print(f"📧 Email approach: {strategy.get('email_approach', 'Not defined')}")
                print(f"💬 Communication tone: {strategy.get('communication_tone', 'Not defined')}")
            
        except Exception as analysis_error:
            print(f"⚠️ Error getting comprehensive analysis: {str(analysis_error)}")
            import traceback
            traceback.print_exc()
            
            # Fallback to basic analysis
            context_analysis["profile_analysis"] = {
                "error": str(analysis_error),
                "analysis_completed": False,
                "confidence_level": "Low"
            }
            context_analysis["writing_style_analysis"] = {
                "error": str(analysis_error),
                "writing_style_detected": False,
                "confidence_level": "Low"
            }
            context_analysis["combined_personalization"] = {
                "error": str(analysis_error),
                "strategy_created": False,
                "overall_confidence": "Low"
        }
        
        return jsonify({
            "success": True,
            "context_analysis": context_analysis
        })
        
    except Exception as error:
        print(f"❌ Error getting context analysis: {str(error)}")
        return jsonify({
            "success": False,
            "error": str(error)
        })

@app.route('/dashboard/<user_id>')
def user_dashboard(user_id):
    """User-specific dashboard"""
    return render_template('user_dashboard.html', user_id=user_id)

@app.route('/context-viewer')
def context_viewer():
    """Serve the context viewer page"""
    return render_template('context_viewer.html')

@app.route('/test-html-conversion')
def test_html_conversion():
    """Test route to verify HTML conversion is working"""
    manager = ComposioSaaSManager()
    test_text = "Hi [Name],\n\n**This is a test bold text** and this is normal text.\n\nBest regards,\n[Sender]"
    html_result = manager._convert_to_html_format(test_text)
    
    return {
        "success": True,
        "original_text": test_text,
        "html_result": html_result,
        "contains_strong": "<strong>" in html_result,
        "test_message": "HTML conversion test completed"
    }

# Gmail test route removed - using Node (Nodemailer) for email sending

# Gmail connection test route removed - using Node (Nodemailer) for email sending

# Gmail HTML email test route removed - using Node (Nodemailer) for email sending

@app.route('/api/test-cors', methods=['GET', 'OPTIONS'])
def test_cors():
    """Test endpoint to verify CORS is working"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    origin = request.headers.get('Origin', 'Unknown')
    allowed_origins = [
        'http://localhost:3000',
        'https://www.sendlume.com',
        'https://sendlume.com',
        'https://sendlumetrial.vercel.app'
    ]
    
    cors_status = "allowed" if origin in allowed_origins else "blocked"
    
    return jsonify({
        "success": True,
        "message": "CORS is working!",
        "timestamp": datetime.now().isoformat(),
        "origin": origin,
        "cors_status": cors_status,
        "allowed_origins": allowed_origins,
        "headers_received": dict(request.headers)
    })

@app.route('/keepAlive', methods=['GET', 'OPTIONS'])
def keep_alive():
    """Keep alive endpoint for frontend health check"""
    if request.method == 'OPTIONS':
        # Handle preflight request
        return jsonify({'status': 'ok'})
    
    return jsonify({
        "status": "alive",
        "timestamp": datetime.now().isoformat(),
        "message": "Backend is running",
        "cors_enabled": True,
        "allowed_origins": [
            'http://localhost:3000',
            'https://www.sendlume.com',
            'https://sendlume.com',
            'https://sendlumetrial.vercel.app'
        ]
    })

@app.route('/health', methods=['GET', 'OPTIONS'])
def health_check():
    """Health check endpoint for monitoring"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "service": "Sendlume Backend",
        "version": "1.0.0",
        "cors": "enabled"
    })

@app.route('/api/user/current/analysis', methods=['GET', 'OPTIONS'])
def get_current_user_analysis():
    """Get current user's writing style analysis from MongoDB via Node.js"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        # Get user_id from query params or headers
        user_id = request.args.get('user_id') or request.headers.get('x-user-id')
        if not user_id:
            return jsonify({
                "success": False,
                "error": "user_id is required"
            }), 400
        
        # Call Node.js API to get analysis from MongoDB
        url = f"{NODE_API_BASE}/api/analyze/context-analysis"
        headers = _node_headers(user_id)
        
        print(f"🔍 Fetching analysis for user {user_id} from Node.js")
        response = requests.get(url, headers=headers, timeout=30)
        
        if response.status_code == 200:
            analysis_data = response.json()
            print(f"✅ Analysis retrieved: {analysis_data}")
            return jsonify({
                "success": True,
                "analysis": analysis_data
            })
        else:
            print(f"❌ Failed to get analysis: {response.status_code}")
            return jsonify({
                "success": False,
                "error": "No analysis found"
            }), 404
            
    except Exception as e:
        print(f"❌ Error getting analysis: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route('/api/user/current/compose-email', methods=['POST', 'OPTIONS'])
def compose_email_current_user():
    """Compose email for current user (campaign generation) using AI pipeline"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400
        
        prompt = data.get('prompt', '')
        recipient_email = data.get('recipient_email', '')
        subject = data.get('subject', '')
        pdf_content = data.get('pdf_content', '')
        email_template_context = data.get('email_template_context', '')
        notion_content = data.get('notion_content', '')
        refresh_writing_style = data.get('refresh_writing_style', False)
        user_id = data.get('user_id') or request.headers.get('x-user-id')
        
        if not prompt:
            return jsonify({
                "success": False,
                "error": "Prompt is required"
            }), 400
        
        if not user_id:
            return jsonify({
                "success": False,
                "error": "user_id is required"
            }), 400
        
        print(f"🤖 AI Email Generation for user {user_id}")
        print(f"   Prompt: {prompt[:100]}...")
        print(f"   Refresh analysis: {refresh_writing_style}")
        
        # Call the existing compose_personalized_email function
        result = saas_manager.compose_personalized_email(
            user_id=user_id,
            prompt=prompt,
            recipient_email=recipient_email,
            subject=subject,
            pdf_content=pdf_content,
            email_template_context=email_template_context,
            notion_content=notion_content,
            refresh_writing_style=refresh_writing_style
        )
        
        print(f"✅ AI Generation result: {result}")
        print(f"🔍 Result type: {type(result)}")
        print(f"🔍 Result keys: {list(result.keys()) if isinstance(result, dict) else 'Not a dict'}")
        
        # Extract email content from result
        if result and isinstance(result, dict) and result.get("success"):
            email_content = result.get("email", {})
            analysis = result.get("analysis", {})
            
            print(f"🔍 Email content: {email_content}")
            print(f"🔍 Analysis: {analysis}")
            
            # Auto-save the analysis to MongoDB via Node.js
            if analysis:
                try:
                    print(f"💾 Auto-saving analysis to MongoDB...")
                    node_save_analysis(user_id, analysis)
                    print(f"✅ Analysis saved successfully")
                except Exception as save_error:
                    print(f"⚠️ Warning: Failed to save analysis: {save_error}")
            
            # Check what fields are actually available
            subject = email_content.get("subject")
            content = email_content.get("content") or email_content.get("body") or email_content.get("html_body")
            
            print(f"🔍 Final subject: {subject}")
            print(f"🔍 Final content: {content[:100] if content else 'None'}...")
            
            return jsonify({
                "success": True,
                "email": {
                    "subject": subject or f"Re: {prompt[:50]}...",
                    "content": content or "Generated email content"
                },
                "analysis": analysis,
                "writing_style": analysis.get("writing_style_analysis", {})
            })
        else:
            return jsonify({
                "success": False,
                "error": result.get("error", "Failed to generate email")
            }), 500
            
    except Exception as e:
        print(f"❌ Error in compose_email_current_user: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@app.route('/api/user/current/campaigns/draft', methods=['POST', 'OPTIONS'])
def save_campaign_draft():
    """Save campaign as draft to MongoDB via Node.js"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Campaign data required"
            }), 400
        
        user_id = data.get('user_id') or request.headers.get('x-user-id')
        if not user_id:
            return jsonify({
                "success": False,
                "error": "user_id is required"
            }), 400
        
        # Prepare campaign data
        campaign_data = {
            "name": data.get("name", ""),
            "sender_email": data.get("senderEmail", ""),
            "receiver_list": data.get("receiverList", ""),
            "email_subject": data.get("emailSubject", ""),
            "email_content": data.get("emailContent", ""),
            "prompt": data.get("prompt", ""),
            "status": "draft",
            "created_at": datetime.now().isoformat()
        }
        
        print(f"💾 Saving campaign draft for user {user_id}: {campaign_data['name']}")
        
        # Save campaign draft to Node.js MongoDB
        url = f"{NODE_API_BASE}/api/campaigns/draft"
        payload = {
            "name": campaign_data["name"],
            "senderEmail": campaign_data["sender_email"],
            "receiverList": campaign_data["receiver_list"],
            "emailSubject": campaign_data["email_subject"],
            "emailContent": campaign_data["email_content"],
            "prompt": campaign_data["prompt"]
        }
        headers = _node_headers(user_id)
        
        print(f"💾 Saving campaign draft to Node.js: {url}")
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Campaign draft saved: {result}")
            return jsonify({
                "success": True,
                "message": "Campaign draft saved successfully to MongoDB",
                "campaign_id": result.get("campaign_id"),
                "user_id": user_id
            })
        else:
            print(f"❌ Failed to save campaign draft: {response.status_code}")
            return jsonify({
                "success": False,
                "error": "Failed to save campaign draft"
            }), 500
        
    except Exception as e:
        print(f"❌ Error saving campaign draft: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

def main():
    """Main function to run the SaaS application"""
    
    print("🚀 Starting Sendlume Backend...")
    print("   🔧 Fixed: Better error handling for API mismatches")
    print("   🌐 Fixed: CORS configuration for production domains")
    
    print("\n💡 Auth Config Setup:")
    notion_id = CONFIG["AUTH_CONFIG_IDS"]["notion"] 
    
    if notion_id:
        print(f"   ✅ Notion: Configured ({notion_id})")
    else:
        print("   ⚠️ Notion: Not configured")
    
    print("\n🌐 CORS Configuration:")
    print("   ✅ Allowed Origins:")
    print("      - http://localhost:3000 (Development)")
    print("      - https://www.sendlume.com (Production)")
    print("      - https://sendlume.com (Production)")
    print("      - https://sendlumetrial.vercel.app (Vercel)")
    
    print("\n🔧 Environment Variables:")
    print(f"   ✅ COMPOSIO_API_KEY: {'Set' if API_KEYS['COMPOSIO_API_KEY'] else 'Missing'}")
    print(f"   ✅ OPENAI_API_KEY: {'Set' if API_KEYS['OPENAI_API_KEY'] else 'Missing'}")
    print(f"   ✅ GEMINI_API_KEY: {'Set' if API_KEYS['GEMINI_API_KEY'] else 'Missing'}")
    
    # Run Flask app
    app.run(debug=True, host='0.0.0.0', port=5000)

if __name__ == "__main__":
    main()
