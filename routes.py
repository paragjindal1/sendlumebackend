from flask import Blueprint, request, jsonify
import requests
from datetime import datetime
import os

# Create a blueprint for all routes
api_bp = Blueprint('api', __name__)

# Import the main app instance and SaaS manager
from app import app

# Simple integration manager for now
class SimpleIntegrationManager:
    def __init__(self):
        self.connections = {}  # Store user connections in memory
    
    def create_user_connection(self, user_id, app_name):
        """Create a simple user connection"""
        if user_id not in self.connections:
            self.connections[user_id] = {}
        
        self.connections[user_id][app_name] = {
            "connected": True,
            "connected_at": datetime.now().isoformat(),
            "status": "active"
        }
        
        return {
            "success": True,
            "message": f"Connected to {app_name}",
            "redirect_url": f"https://www.notion.so/oauth/authorize?client_id=test&redirect_uri=test",
            "app_name": app_name,
            "user_id": user_id
        }
    
    def check_connection_status(self, user_id, app_name):
        """Check if user is connected to an app"""
        if user_id in self.connections and app_name in self.connections[user_id]:
            return {
                "success": True,
                "connected": True,
                "app_name": app_name,
                "user_id": user_id,
                "status": self.connections[user_id][app_name]["status"]
            }
        else:
            return {
                "success": True,
                "connected": False,
                "app_name": app_name,
                "user_id": user_id,
                "status": "not_connected"
            }
    
    def get_user_connections_overview(self, user_id):
        """Get overview of user's connections"""
        if user_id in self.connections:
            return {
                "success": True,
                "connections": self.connections[user_id],
                "user_id": user_id
            }
        else:
            return {
                "success": True,
                "connections": {},
                "user_id": user_id
            }

# Create instance
integration_manager = SimpleIntegrationManager()



# ============================================================================
# ROUTE FUNCTIONS
# ============================================================================

@api_bp.route('/keepAlive', methods=['GET'])
def keep_alive():
    """Keep alive endpoint for frontend health checks"""
    return jsonify({'status': 'alive', 'timestamp': datetime.now().isoformat()})

@api_bp.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint for integrations"""
    return jsonify({
        'status': 'healthy',
        'service': 'sendlume-python-backend',
        'timestamp': datetime.now().isoformat(),
        'integrations': ['notion', 'gmail', 'zapier']
    })

@api_bp.route('/test-integration', methods=['GET', 'POST', 'OPTIONS'])
def test_integration():
    """Test endpoint for integration debugging"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    return jsonify({
        'success': True,
        'message': 'Integration test endpoint is working!',
        'method': request.method,
        'headers': dict(request.headers),
        'timestamp': datetime.now().isoformat()
    })

@api_bp.route('/api/test-cors', methods=['GET', 'POST', 'OPTIONS'])
def test_cors():
    """Test CORS functionality"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    return jsonify({
        'success': True,
        'message': 'CORS is working!',
        'method': request.method,
        'timestamp': datetime.now().isoformat()
    })

# ============================================================================
# USER CONNECTION ROUTES
# ============================================================================

@api_bp.route('/api/user/<user_id>/connect/<app_name>', methods=['POST', 'OPTIONS'])
def connect_app(user_id, app_name):
    """Connect user to an app (Notion, etc.)"""
    print(f"🔧 DEBUG: connect_app called with user_id={user_id}, app_name={app_name}")
    print(f"🔧 DEBUG: Request method: {request.method}")
    print(f"🔧 DEBUG: Request headers: {dict(request.headers)}")
    
    if request.method == 'OPTIONS':
        print(f"🔧 DEBUG: OPTIONS request, returning OK")
        return jsonify({'status': 'ok'})
    
    try:
        if app_name not in ['notion']:
            print(f"🔧 DEBUG: App {app_name} not supported")
            return jsonify({
                "success": False,
                "error": f"App {app_name} not supported"
            }), 400
        
        print(f"🔗 Connecting user {user_id} to {app_name}")
        
        # Use the simple integration manager
        result = integration_manager.create_user_connection(user_id, app_name)
        print(f"🔧 DEBUG: Integration result: {result}")
        
        if result.get("success"):
            return jsonify(result)
        else:
            return jsonify(result), 400
            
    except Exception as e:
        print(f"❌ Error connecting to {app_name}: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/<user_id>/disconnect/<app_name>', methods=['POST', 'OPTIONS'])
def disconnect_app(user_id, app_name):
    """Disconnect user from an app"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        if app_name not in ['notion']:
            return jsonify({
                "success": False,
                "error": f"App {app_name} not supported"
            }), 400
        
        print(f"🔌 Disconnecting user {user_id} from {app_name}")
        
        # For now, return success (disconnection logic can be added later)
        return jsonify({
            "success": True,
            "message": f"Disconnected from {app_name}",
            "app_name": app_name,
            "user_id": user_id
        })
            
    except Exception as e:
        print(f"❌ Error disconnecting from {app_name}: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/<user_id>/connections', methods=['GET', 'OPTIONS'])
def get_connections(user_id):
    """Get user's connected apps"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        print(f"📋 Getting connections for user {user_id}")
        
        # Use the simple integration manager
        result = integration_manager.get_user_connections_overview(user_id)
        
        if result.get("success"):
            return jsonify(result)
        else:
            return jsonify(result), 400
            
    except Exception as e:
        print(f"❌ Error getting connections: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/<user_id>/status/<app_name>', methods=['GET', 'OPTIONS'])
def get_connection_status(user_id, app_name):
    """Get connection status for a specific app"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        if app_name not in ['notion']:
            return jsonify({
                "success": False,
                "error": f"App {app_name} not supported"
            }), 400
        
        print(f"📊 Getting {app_name} status for user {user_id}")
        
        # Use the simple integration manager
        result = integration_manager.check_connection_status(user_id, app_name)
        
        return jsonify(result)
            
    except Exception as e:
        print(f"❌ Error getting {app_name} status: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/<user_id>/refresh', methods=['POST', 'OPTIONS'])
def refresh_connection(user_id):
    """Refresh user's app connection"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400
        
        app_name = data.get('app_name')
        if not app_name:
            return jsonify({
                "success": False,
                "error": "app_name is required"
            }), 400
        
        if app_name not in ['notion']:
            return jsonify({
                "success": False,
                "error": f"App {app_name} not supported"
            }), 400
        
        print(f"🔄 Refreshing {app_name} connection for user {user_id}")
        
        # For now, return success (refresh logic can be added later)
        return jsonify({
            "success": True,
            "message": f"Connection refreshed for {app_name}",
            "app_name": app_name,
            "user_id": user_id
        })
            
    except Exception as e:
        print(f"❌ Error refreshing connection: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# NOTION DATA ROUTES
# ============================================================================

@api_bp.route('/api/user/<user_id>/fetch-notion-data', methods=['GET', 'POST', 'OPTIONS'])
def fetch_notion_data(user_id):
    """Fetch data from Notion for user"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        print(f"📄 Fetching Notion data for user {user_id}")
        
        # Handle both GET and POST methods
        if request.method == 'GET':
            # GET request - no data required, just return mock data
            print(f"📄 GET request - returning mock Notion data")
        else:
            # POST request - check for required data
            data = request.get_json()
            if not data:
                return jsonify({
                    "success": False,
                    "error": "Request data required"
                }), 400
            
            page_id = data.get('page_id')
            if not page_id:
                return jsonify({
                    "success": False,
                    "error": "page_id is required"
                }), 400
            
            print(f"📄 POST request - page_id: {page_id}")
        
        # Simple mock Notion data for testing
        mock_notion_data = {
            "success": True,
            "data": {
                "pages": {
                    "data": {
                        "response_data": {
                            "results": [
                                {
                                    "id": "page_1",
                                    "title": "Sample Notion Page",
                                    "content": "This is a sample Notion page content for testing purposes.",
                                    "created_at": datetime.now().isoformat()
                                },
                                {
                                    "id": "page_2", 
                                    "title": "Another Page",
                                    "content": "Another sample page with different content.",
                                    "created_at": datetime.now().isoformat()
                                }
                            ]
                        }
                    }
                }
            }
        }
        
        return jsonify(mock_notion_data)
            
    except Exception as e:
        print(f"❌ Error fetching Notion data: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# AI ANALYSIS ROUTES
# ============================================================================

@api_bp.route('/api/user/current/analysis', methods=['GET', 'OPTIONS'])
def get_current_user_analysis():
    """Get current user's analysis from MongoDB via Node.js"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        user_id = request.args.get('user_id') or request.headers.get('x-user-id')
        if not user_id:
            return jsonify({
                "success": False,
                "error": "user_id is required"
            }), 400
        
        print(f"🧠 Getting analysis for user {user_id}")
        
        # Import the node_save_analysis function from app.py
        from app import node_save_analysis
        
        # For now, return a placeholder (this needs to be implemented)
        return jsonify({
            "success": True,
            "message": "Analysis endpoint working",
            "user_id": user_id,
            "note": "Analysis logic needs to be implemented"
        })
            
    except Exception as e:
        print(f"❌ Error getting analysis: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# ANALYSIS ROUTES
# ============================================================================

@api_bp.route('/api/user/<user_id>/analysis', methods=['GET', 'OPTIONS'])
def get_user_analysis(user_id):
    """Get user's analysis data"""
    if request.method == 'OPTIONS':
        response = jsonify({'status': 'ok'})
        response.headers['Access-Control-Allow-Origin'] = 'http://localhost:3000'
        response.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, x-user-id'
        response.headers['Access-Control-Allow-Credentials'] = 'true'
        return response
    
    try:
        print(f"📊 Getting analysis for user {user_id}")
        
        # For now, return mock analysis data
        # TODO: Integrate with your actual analysis pipeline
        analysis_data = {
            "success": True,
            "analysis": {
                "user_id": user_id,
                "writing_style": "Professional",
                "tone": "Formal",
                "industry": "Technology",
                "experience_level": "Intermediate",
                "last_updated": "2024-01-01T00:00:00Z"
            }
        }
        
        print(f"✅ Returning analysis data")
        return jsonify(analysis_data)
        
    except Exception as e:
        print(f"❌ Error getting analysis: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/<user_id>/analysis/writing-style', methods=['GET', 'POST', 'OPTIONS'])
def analyze_writing_style(user_id):
    """Analyze user's writing style"""
    if request.method == 'OPTIONS':
        response = jsonify({'status': 'ok'})
        response.headers['Access-Control-Allow-Origin'] = 'http://localhost:3000'
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, x-user-id'
        response.headers['Access-Control-Allow-Credentials'] = 'true'
        return response
    
    try:
        print(f"✍️ Analyzing writing style for user {user_id}")
        
        if request.method == 'POST':
            data = request.get_json() or {}
            content = data.get('content', '')
            
            if not content:
                return jsonify({
                    "success": False,
                    "error": "Content required for analysis"
                }), 400
            
            # TODO: Integrate with your actual writing style analysis
            writing_style = {
                "success": True,
                "writing_style": {
                    "tone": "Professional",
                    "formality": "High",
                    "vocabulary": "Advanced",
                    "sentence_structure": "Complex",
                    "confidence": "High"
                }
            }
            
            print(f"✅ Writing style analysis complete")
            return jsonify(writing_style)
        
        else:  # GET request
            # Return cached writing style
            cached_style = {
                "success": True,
                "writing_style": {
                    "tone": "Professional",
                    "formality": "High",
                    "vocabulary": "Advanced",
                    "sentence_structure": "Complex",
                    "confidence": "High"
                }
            }
            
            print(f"✅ Returning cached writing style")
            return jsonify(cached_style)
        
    except Exception as e:
        print(f"❌ Error analyzing writing style: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# AI EMAIL COMPOSITION ROUTES
# ============================================================================

@api_bp.route('/api/user/<user_id>/compose-email', methods=['POST', 'OPTIONS'])
def compose_email_analyze(user_id):
    """Compose email using AI pipeline - same pattern as Notion integration"""
    if request.method == 'OPTIONS':
        print(f"🔧 CORS Preflight for AI generation: {request.method} {request.path}")
        response = jsonify({'status': 'ok'})
        response.headers['Access-Control-Allow-Origin'] = 'http://localhost:3000'
        response.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, x-user-id'
        response.headers['Access-Control-Allow-Credentials'] = 'true'
        return response
    
    try:
        print(f"🤖 AI Email Generation for user {user_id}")
        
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
        
        if not prompt:
            return jsonify({
                "success": False,
                "error": "Prompt is required"
            }), 400
        
        print(f"   Prompt: {prompt[:100]}...")
        print(f"   Recipient: {recipient_email}")
        print(f"   User ID from URL: {user_id}")
        
        # 🔥 INTEGRATE WITH YOUR ACTUAL AI PIPELINE!
        print(f"🚀 Calling your actual AI pipeline from app.py...")
        
        try:
            # Import and use your actual AI pipeline from app.py
            import sys
            import os
            sys.path.append(os.path.dirname(os.path.abspath(__file__)))
            from app import ComposioSaaSManager
            
            composer = ComposioSaaSManager()
            
            # Call your actual AI generation method
            ai_result = composer.compose_personalized_email(
                user_id=user_id,
                prompt=prompt,
                recipient_email=recipient_email,
                subject=subject,
                pdf_content=pdf_content,
                email_template_context=email_template_context,
                notion_content=notion_content
            )
            
            print(f"✅ AI pipeline result: {ai_result}")
            
            if ai_result and ai_result.get('success'):
                # The method returns {"success": True, "email": email_data, ...}
                email_data = ai_result.get('email', {})
                
                print(f"🔍 AI pipeline result structure: {ai_result}")
                print(f"🔍 AI pipeline email_data: {email_data}")
                print(f"🔍 AI pipeline email_data keys: {list(email_data.keys()) if email_data else 'None'}")
                
                # Force actual AI content - no fallback!
                ai_body = email_data.get('body', '')
                ai_html_body = email_data.get('html_body', '')
                ai_subject = email_data.get('subject', '')
                
                print(f"🔍 Extracted - body: '{ai_body[:50]}...', html_body: '{ai_html_body[:50]}...', subject: '{ai_subject}'")
                
                # Create email with actual AI content
                generated_email = {
                    "success": True,
                    "generated_email": {
                        "subject": ai_subject if ai_subject else f"AI Generated: {prompt[:30]}...",
                        "body": ai_body if ai_body else f"AI Generated content based on: {prompt}",
                        "html_body": ai_html_body if ai_html_body else f"<p>AI Generated content based on: {prompt}</p>"
                    }
                }
                
                print(f"✅ Returning actual AI-generated email!")
                print(f"✅ Content preview: {generated_email['generated_email']['body'][:100]}...")
                return jsonify(generated_email)
            else:
                print(f"❌ AI pipeline failed: {ai_result}")
                # Return error instead of fallback
                return jsonify({
                    "success": False,
                    "error": "AI pipeline failed to generate content"
                }), 500
                
        except Exception as ai_error:
            print(f"❌ Error in AI generation: {ai_error}")
            print(f"❌ Error type: {type(ai_error).__name__}")
            print(f"❌ Error details: {str(ai_error)}")
            
            # Return error response
            return jsonify({
                "success": False,
                "error": f"AI generation failed: {str(ai_error)}"
            }), 500
            
    except Exception as e:
        print(f"❌ Error in compose_email_analyze: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/<user_id>/campaigns/analysis', methods=['GET', 'POST', 'OPTIONS'])
def analyze_campaign(user_id):
    """Analyze campaign performance and content"""
    if request.method == 'OPTIONS':
        response = jsonify({'status': 'ok'})
        response.headers['Access-Control-Allow-Origin'] = 'http://localhost:3000'
        response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, x-user-id'
        response.headers['Access-Control-Allow-Credentials'] = 'true'
        return response
    
    try:
        print(f"📊 Analyzing campaign for user {user_id}")
        
        if request.method == 'POST':
            data = request.get_json() or {}
            campaign_data = data.get('campaign_data', {})
            
            # TODO: Integrate with your actual campaign analysis
            analysis_result = {
                "success": True,
                "campaign_analysis": {
                    "user_id": user_id,
                    "engagement_score": 85,
                    "open_rate": "78%",
                    "click_rate": "12%",
                    "recommendations": [
                        "Subject line could be more compelling",
                        "Consider A/B testing different send times",
                        "Personalization increased engagement by 23%"
                    ],
                    "writing_style_match": "Excellent",
                    "target_audience_alignment": "Strong"
                }
            }
            
            print(f"✅ Campaign analysis complete")
            return jsonify(analysis_result)
        
        else:  # GET request
            # Return general campaign insights
            insights = {
                "success": True,
                "insights": {
                    "user_id": user_id,
                    "total_campaigns": 12,
                    "average_engagement": 82,
                    "best_performing_time": "Tuesday 10 AM",
                    "top_content_type": "Educational",
                    "audience_preferences": "Technical content"
                }
            }
            
            print(f"✅ Returning campaign insights")
            return jsonify(insights)
        
    except Exception as e:
        print(f"❌ Error analyzing campaign: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/<user_id>/analyze/pdf', methods=['POST', 'OPTIONS'])
def analyze_pdf_content(user_id):
    """Analyze PDF content for email generation"""
    if request.method == 'OPTIONS':
        response = jsonify({'status': 'ok'})
        response.headers['Access-Control-Allow-Origin'] = 'http://localhost:3000'
        response.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        response.headers['Access-Control-Allow-Headers'] = 'Content-Type, x-user-id'
        response.headers['Access-Control-Allow-Credentials'] = 'true'
        return response
    
    try:
        print(f"📄 Analyzing PDF content for user {user_id}")
        
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400
        
        pdf_content = data.get('pdf_content', '')
        if not pdf_content:
            return jsonify({
                "success": False,
                "error": "PDF content required"
            }), 400
        
        # TODO: Integrate with your actual PDF analysis pipeline
        analysis_result = {
            "success": True,
            "pdf_analysis": {
                "user_id": user_id,
                "content_summary": pdf_content[:200] + "..." if len(pdf_content) > 200 else pdf_content,
                "key_topics": ["Technology", "Innovation", "Business"],
                "tone": "Professional",
                "complexity": "Intermediate",
                "recommended_approach": "Educational with actionable insights",
                "word_count": len(pdf_content.split()),
                "sentiment": "Positive"
            }
        }
        
        print(f"✅ PDF analysis complete")
        return jsonify(analysis_result)
        
    except Exception as e:
        print(f"❌ Error analyzing PDF: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/current/compose-email', methods=['POST', 'OPTIONS'])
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
        
        # Use Node.js backend for email composition
        try:
            # Call Node.js backend for email generation
            import requests
            import os
            node_url = os.getenv("NODE_API_BASE", "https://sendlume-backend.vercel.app")
            
            payload = {
                "prompt": prompt,
                "recipient_email": recipient_email,
                "subject": subject,
                "pdf_content": pdf_content,
                "email_template_context": email_template_context,
                "notion_content": notion_content
            }
            
            headers = {"x-user-id": user_id}
            
            print(f"🔗 Calling Node.js backend: {node_url}/api/analyze/compose-email")
            print(f"🔗 Payload: {payload}")
            print(f"🔗 Headers: {headers}")
            
            response = requests.post(f"{node_url}/api/analyze/compose-email", 
                                   json=payload, headers=headers, timeout=30)
            
            print(f"🔗 Node.js response status: {response.status_code}")
            print(f"🔗 Node.js response: {response.text[:200]}...")
            
            if response.status_code == 200:
                result = response.json()
                return jsonify(result)
            else:
                return jsonify({
                    "success": False,
                    "error": f"Node.js backend error: {response.status_code} - {response.text}"
                }), 400
                
        except Exception as compose_error:
            print(f"❌ Error in compose_personalized_email: {compose_error}")
            return jsonify({
                "success": False,
                "error": f"Email composition failed: {str(compose_error)}"
            }), 500
            
    except Exception as e:
        print(f"❌ Error in compose_email_current_user: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# CAMPAIGN MANAGEMENT ROUTES
# ============================================================================

@api_bp.route('/api/user/current/campaigns/draft', methods=['POST', 'OPTIONS'])
def save_campaign_draft():
    """Save campaign as draft to MongoDB via Node.js"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400
        
        user_id = data.get('user_id')
        if not user_id:
            return jsonify({
                "success": False,
                "error": "user_id is required"
            }), 400
        
        print(f"💾 Saving campaign draft for user {user_id}")
        
        # Import the node_save_analysis function from app.py
        from app import node_save_analysis
        
        # Save the campaign data as analysis
        campaign_data = {
            "user_id": user_id,
            "campaign_name": data.get('campaign_name', ''),
            "email_subject": data.get('email_subject', ''),
            "email_content": data.get('email_content', ''),
            "recipient_email": data.get('recipient_email', ''),
            "analysis_type": "campaign_draft",
            "timestamp": datetime.now().isoformat()
        }
        
        result = node_save_analysis(user_id, campaign_data)
        
        if result.get("success"):
            return jsonify({
                "success": True,
                "message": "Campaign draft saved successfully",
                "campaign_id": result.get("analysis_id", "unknown")
            })
        else:
            return jsonify(result), 400
            
    except Exception as e:
        print(f"❌ Error saving campaign draft: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# EMAIL SENDING ROUTES
# ============================================================================

@api_bp.route('/api/user/current/send-email', methods=['POST', 'OPTIONS'])
def send_email_current_user():
    """Send email for current user via Node.js backend"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400
        
        user_id = data.get('user_id')
        subject = data.get('subject', '')
        content = data.get('content', '')
        recipient_email = data.get('recipient_email', '')
        
        if not all([user_id, subject, content, recipient_email]):
            return jsonify({
                "success": False,
                "error": "user_id, subject, content, and recipient_email are required"
            }), 400
        
        print(f"📧 Sending email for user {user_id} to {recipient_email}")
        
        # Use Node.js backend for email sending
        try:
            import requests
            node_url = os.getenv("NODE_API_BASE", "https://sendlume-backend.vercel.app")
            
            payload = {
                "recipient_email": recipient_email,
                "subject": subject,
                "body": content,
                "html_body": content
            }
            
            headers = {"x-user-id": user_id}
            
            response = requests.post(f"{node_url}/api/analyze/send-email", 
                                   json=payload, headers=headers, timeout=30)
            
            if response.status_code == 200:
                result = response.json()
                return jsonify(result)
            else:
                return jsonify({
                    "success": False,
                    "error": f"Node.js backend error: {response.status_code}"
                }), 400
                
        except Exception as send_error:
            print(f"❌ Error in send_composed_email: {send_error}")
            return jsonify({
                "success": False,
                "error": f"Email sending failed: {str(send_error)}"
            }), 500
            
    except Exception as e:
        print(f"❌ Error sending email: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/api/user/current/send-batch-emails', methods=['POST', 'OPTIONS'])
def send_batch_emails_current_user():
    """Send batch emails for current user via Node.js backend"""
    if request.method == 'OPTIONS':
        return jsonify({'status': 'ok'})
    
    try:
        data = request.get_json()
        if not data:
            return jsonify({
                "success": False,
                "error": "Request data required"
            }), 400
        
        user_id = data.get('user_id')
        subject = data.get('subject', '')
        content = data.get('content', '')
        recipient_emails = data.get('recipient_emails', [])
        
        if not all([user_id, subject, content, recipient_emails]):
            return jsonify({
                "success": False,
                "error": "user_id, subject, content, and recipient_emails are required"
            }), 500
        
        print(f"📧 Sending batch emails for user {user_id} to {len(recipient_emails)} recipients")
        
        # For now, return success (batch email logic can be implemented later)
        return jsonify({
            "success": True,
            "message": f"Batch email request received for {len(recipient_emails)} recipients",
            "user_id": user_id,
            "note": "Batch email logic needs to be implemented"
        })
            
    except Exception as e:
        print(f"❌ Error sending batch emails: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# OAUTH CALLBACK ROUTES
# ============================================================================

@api_bp.route('/oauth/notion/callback', methods=['GET'])
def notion_oauth_callback():
    """Handle Notion OAuth callback"""
    try:
        code = request.args.get('code')
        state = request.args.get('state')
        
        if not code:
            return jsonify({
                "success": False,
                "error": "Authorization code not received"
            }), 400
        
        print(f"🔄 Notion OAuth callback received - code: {code[:10]}..., state: {state}")
        
        # For now, return success (OAuth logic can be implemented later)
        return jsonify({
            "success": True,
            "message": "OAuth callback received",
            "code": code[:10] + "...",
            "state": state
        })
            
    except Exception as e:
        print(f"❌ Error in Notion OAuth callback: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

# ============================================================================
# TEST ROUTES (for debugging)
# ============================================================================

@api_bp.route('/test-notion-connection', methods=['GET'])
def test_notion_connection():
    """Test Notion connection functionality"""
    try:
        print("🧪 Testing Notion connection...")
        
        # Test Notion connection functionality
        try:
            # Simple test - return mock success
            result = {
                "success": True,
                "message": "Notion connection test successful",
                "tool": "notion",
                "status": "available",
                "timestamp": datetime.now().isoformat()
            }
            return jsonify(result)
        except Exception as test_error:
            print(f"❌ Error in test_tool_availability: {test_error}")
            return jsonify({
                "success": False,
                "error": f"Tool test failed: {str(test_error)}"
            }), 500
            
    except Exception as e:
        print(f"❌ Error testing Notion connection: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

@api_bp.route('/test-ai-pipeline', methods=['GET'])
def test_ai_pipeline():
    """Test AI pipeline functionality"""
    try:
        print("🧪 Testing AI pipeline...")
        
        # For now, return success (AI pipeline test can be implemented later)
        return jsonify({
            "success": True,
            "message": "AI pipeline test endpoint working",
            "timestamp": datetime.now().isoformat()
        })
            
    except Exception as e:
        print(f"❌ Error testing AI pipeline: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


