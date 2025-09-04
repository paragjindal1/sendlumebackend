"""
Searching.py - Email Research and Enhancement System
Provides research on email writing, first line suggestions, subject lines, and magical words
before sending to Gemini for email generation.
"""

import os
import time
from typing import Dict, List, Any, Optional
from composio import Composio

class EmailResearchManager:
    """Manages email research using Composio search to enhance prompts"""
    
    def __init__(self):
        self.composio = Composio(api_key=os.getenv("COMPOSIO_API_KEY"))
        self.search_cache = {}  # Simple cache for search results
        self.available_search_slugs = []
        
        # List available tools for debugging
        self._list_available_tools()
    
    def _list_available_tools(self):
        """List available Composio search tools for debugging"""
        try:
            print("🔍 Checking available Composio search tools...")
            
            # Test specific search tools directly
            test_slugs = [
                "COMPOSIO_SEARCH_DUCK_DUCK_GO_SEARCH",
                "COMPOSIO_SEARCH_GOOGLE_SEARCH", 
                "COMPOSIO_SEARCH_SEARCH",
                "COMPOSIO_SEARCH_BING_SEARCH"
            ]
            
            available_tools = []
            
            for slug in test_slugs:
                try:
                    print(f"   🔍 Testing {slug}...")
                    # Use the tools parameter to get a specific tool with user_id
                    tools = self.composio.tools.get(user_id="0000-0000-0000", tools=[slug])
                    if tools and len(tools) > 0:
                        print(f"   ✅ {slug} is available")
                        available_tools.append(slug)
                    else:
                        print(f"   ❌ {slug} not found")
                except Exception as e:
                    print(f"   ⚠️ {slug} error: {e}")
                    continue
            
            if available_tools:
                print(f"🎯 Available search tools: {len(available_tools)}")
                for tool in available_tools:
                    print(f"   - {tool}")
                
                self.available_search_slugs = available_tools
                print(f"💾 Stored {len(self.available_search_slugs)} search slugs for use")
            else:
                print("⚠️ No search tools found - will use fallback slugs")
                self.available_search_slugs = []
                
        except Exception as e:
            print(f"⚠️ Could not check search tools: {e}")
            print("💡 Search functionality will still work with fallbacks")
            self.available_search_slugs = []
    
    def _safe_search_execute(self, slug: str, user_id: str, search_args: dict, max_retries: int = 2) -> Optional[dict]:
        """Safely execute search with proper error handling and retries"""
        for attempt in range(max_retries + 1):
            try:
                print(f"   🔍 Attempt {attempt + 1} for {slug}")
                result = self.composio.tools.execute(
                    user_id=user_id,
                    slug=slug,
                    arguments=search_args
                )
                
                # Check if result is valid
                if isinstance(result, dict) and 'data' in result:
                    data = result['data']
                    if isinstance(data, dict) and 'response_data' in data:
                        response = data['response_data']
                        # Check if we have actual content
                        if ('organic_results' in response and len(response['organic_results']) > 0) or \
                           ('results' in response and len(response['results']) > 0) or \
                           'instant_answer' in response:
                            print(f"   ✅ {slug} succeeded on attempt {attempt + 1}")
                            return result
                
                print(f"   ⚠️ {slug} returned invalid result on attempt {attempt + 1}")
                
            except Exception as e:
                print(f"   ⚠️ {slug} failed on attempt {attempt + 1}: {e}")
                if attempt < max_retries:
                    import time
                    wait_time = 2 ** attempt  # Exponential backoff: 1s, 2s, 4s
                    print(f"   ⏳ Waiting {wait_time} seconds before retry...")
                    time.sleep(wait_time)
                else:
                    print(f"   ❌ {slug} failed all {max_retries + 1} attempts")
        
        return None
    
    def _clean_html_text(self, html_text: str) -> str:
        """Clean HTML text and extract readable content"""
        try:
            if not html_text:
                return ""
            
            # Remove HTML tags
            import re
            clean_text = re.sub(r'<[^>]+>', '', html_text)
            
            # Remove URLs
            clean_text = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', clean_text)
            
            # Remove extra whitespace
            clean_text = re.sub(r'\s+', ' ', clean_text)
            
            # Remove special characters
            clean_text = re.sub(r'[^\w\s\.\,\!\?\-\:]', '', clean_text)
            
            # Clean up
            clean_text = clean_text.strip()
            
            # Only return if we have meaningful text
            if len(clean_text) > 20:
                return clean_text
            else:
                return ""
                
        except Exception as e:
            print(f"⚠️ Error cleaning HTML text: {e}")
            return ""
    
    def research_email_writing(self, user_id: str, email_type: str, context: str = "") -> Dict[str, Any]:
        """
        Research email writing best practices, first lines, subject lines, and magical words
        """
        try:
            print(f"🔍 Researching email writing for type: {email_type}")
            
            research_results = {
                "email_type": email_type,
                "first_line_suggestions": [],
                "subject_line_ideas": [],
                "magical_words": [],
                "writing_tips": [],
                "research_quality": "High"
            }
            
            # Search for email writing best practices
            writing_tips = self._search_email_writing_tips(user_id, email_type)
            research_results["writing_tips"] = writing_tips
            
            # Search for first line suggestions
            first_lines = self._search_first_line_suggestions(user_id, email_type, context)
            research_results["first_line_suggestions"] = first_lines
            
            # Search for subject line ideas
            subject_lines = self._search_subject_line_ideas(user_id, email_type, context)
            research_results["subject_line_ideas"] = subject_lines
            
            # Search for magical words/phrases
            magical_words = self._search_magical_words(user_id, email_type, context)
            research_results["magical_words"] = magical_words
            
            print(f"✅ Email research completed: {len(first_lines)} first lines, {len(subject_lines)} subjects, {len(magical_words)} magical words")
            return research_results
            
        except Exception as e:
            print(f"❌ Error in email research: {e}")
            return {
                "email_type": email_type,
                "first_line_suggestions": [],
                "subject_line_ideas": [],
                "magical_words": [],
                "writing_tips": [],
                "research_quality": "Fallback"
            }
    
    def _search_email_writing_tips(self, user_id: str, email_type: str) -> List[str]:
        """Search for email writing best practices"""
        try:
            query = f"best practices for writing {email_type} emails professional communication tips"
            
            # Use discovered search slugs or fallback to defaults
            if hasattr(self, 'available_search_slugs') and self.available_search_slugs:
                search_slugs = self.available_search_slugs
                print(f"🔍 Using discovered search slugs: {search_slugs}")
            else:
                search_slugs = ["COMPOSIO_SEARCH_SEARCH", "COMPOSIO_SEARCH_DUCK_DUCK_GO_SEARCH", "COMPOSIO_SEARCH_GOOGLE_SEARCH"]
                print(f"🔍 Using fallback search slugs: {search_slugs}")
            
            for slug in search_slugs:
                try:
                    print(f"🔍 Trying search with slug: {slug}")
                    print(f"   📝 Query: {query}")
                    print(f"   👤 User ID: {user_id}")
                    
                    # Add search limits for faster results
                    search_args = {
                        "query": query,
                        "max_results": 3,  # Limit to 3 results for speed
                        "include_ads": False,  # Exclude ads
                        "include_instant_answer": True,  # Include text summaries
                        "region": "us",  # Limit region for faster results
                        "time": "y"  # Limit to last year
                    }
                    
                    result = self.composio.tools.execute(
                        user_id=user_id,
                        slug=slug,
                        arguments=search_args
                    )
                    
                    print(f"   📊 Result type: {type(result)}")
                    
                    # Debug: Show result structure
                    if isinstance(result, dict):
                        print(f"   🔍 Result keys: {list(result.keys())}")
                        if 'data' in result:
                            data = result['data']
                            print(f"   📋 Data type: {type(data)}")
                            if isinstance(data, dict):
                                print(f"   📋 Data keys: {list(data.keys())}")
                                if 'response_data' in data:
                                    response = data['response_data']
                                    print(f"   📋 Response keys: {list(response.keys())}")
                                    if 'results' in response:
                                        print(f"   📋 Results count: {len(response['results'])}")
                                        if len(response['results']) > 0:
                                            first_result = response['results'][0]
                                            print(f"   📋 First result keys: {list(first_result.keys())}")
                    
                    # Check for errors in result
                    if hasattr(result, 'error') and result.error:
                        print(f"⚠️ {slug} returned error: {result.error}")
                        continue
                    
                    if isinstance(result, dict):
                        if 'error' in result and result['error']:
                            print(f"⚠️ {slug} returned error: {result['error']}")
                            continue
                        if 'status' in result and result['status'] != 'success':
                            print(f"⚠️ {slug} returned status: {result['status']}")
                            continue
                        if not result or len(result) == 0:
                            print(f"⚠️ {slug} returned empty result")
                            continue
                        
                        # Check if result has meaningful data
                        if 'data' in result:
                            data = result['data']
                            if isinstance(data, dict):
                                if 'response_data' in data:
                                    response = data['response_data']
                                    # Check if we have actual content
                                    has_content = False
                                    if 'organic_results' in response and len(response['organic_results']) > 0:
                                        has_content = True
                                    elif 'results' in response and len(response['results']) > 0:
                                        has_content = True
                                    elif 'instant_answer' in response:
                                        has_content = True
                                    
                                    if not has_content:
                                        print(f"⚠️ {slug} returned no meaningful content")
                                        continue
                                else:
                                    print(f"⚠️ {slug} returned no response_data")
                                    continue
                            else:
                                print(f"⚠️ {slug} returned invalid data format")
                                continue
                        else:
                            print(f"⚠️ {slug} returned no data field")
                            continue
                    
                    print(f"✅ Search successful with {slug}")
                    
                    # Quick debug: Show a sample of what we got
                    if isinstance(result, dict) and 'data' in result:
                        data = result['data']
                        if isinstance(data, dict) and 'response_data' in data:
                            response = data['response_data']
                            if 'organic_results' in response and len(response['organic_results']) > 0:
                                first_result = response['organic_results'][0]
                                print(f"   🎯 Sample organic result: {first_result}")
                            elif 'results' in response and len(response['results']) > 0:
                                first_result = response['results'][0]
                                print(f"   🎯 Sample result: {first_result}")
                    
                    # Extract writing tips from search results
                    tips = self._extract_writing_tips(result)
                    if tips:
                        return tips[:5]  # Return top 5 tips
                    else:
                        print(f"⚠️ {slug} returned no extractable tips")
                        
                except Exception as slug_error:
                    print(f"⚠️ {slug} failed: {slug_error}")
                    continue
            
            # If all searches fail, return empty list (no fallback)
            print("⚠️ All search attempts failed, returning empty list")
            return []
            
        except Exception as e:
            print(f"❌ Search for writing tips failed: {e}")
            return []  # Return empty list instead of fallback
    
    def _search_first_line_suggestions(self, user_id: str, email_type: str, context: str = "") -> List[str]:
        """Search for first line suggestions based on email type and context"""
        try:
            # Build context-aware query
            context_terms = ""
            if context:
                # Extract key terms from context (simple approach)
                words = context.split()[:10]  # First 10 words
                context_terms = " ".join(words)
            
            query = f"professional email first line opening {email_type} {context_terms} greeting examples"
            
            # Use discovered search slugs or fallback to defaults
            if hasattr(self, 'available_search_slugs') and self.available_search_slugs:
                search_slugs = self.available_search_slugs
                print(f"🔍 Using discovered search slugs: {search_slugs}")
            else:
                search_slugs = ["COMPOSIO_SEARCH_SEARCH", "COMPOSIO_SEARCH_DUCK_DUCK_GO_SEARCH", "COMPOSIO_SEARCH_GOOGLE_SEARCH"]
                print(f"🔍 Using fallback search slugs: {search_slugs}")
            
            for slug in search_slugs:
                try:
                    print(f"🔍 Trying first line search with slug: {slug}")
                    
                    # Add search limits for faster results
                    search_args = {
                        "query": query,
                        "max_results": 3,  # Limit to 3 results for speed
                        "include_ads": False,  # Exclude ads
                        "include_instant_answer": True,  # Include text summaries
                        "region": "us",  # Limit region for faster results
                        "time": "y"  # Limit to last year
                    }
                    
                    result = self.composio.tools.execute(
                        user_id=user_id,
                        slug=slug,
                        arguments=search_args
                    )
                    
                    print(f"   📊 Result type: {type(result)}")
                    
                    # Debug: Show result structure
                    if isinstance(result, dict):
                        print(f"   🔍 Result keys: {list(result.keys())}")
                        if 'data' in result:
                            data = result['data']
                            print(f"   📋 Data type: {type(data)}")
                            if isinstance(data, dict):
                                print(f"   📋 Data keys: {list(data.keys())}")
                                if 'response_data' in data:
                                    response = data['response_data']
                                    print(f"   📋 Response keys: {list(response.keys())}")
                                    if 'results' in response:
                                        print(f"   📋 Results count: {len(response['results'])}")
                                        if len(response['results']) > 0:
                                            first_result = response['results'][0]
                                            print(f"   📋 First result keys: {list(first_result.keys())}")
                    
                    # Check for errors in result
                    if hasattr(result, 'error') and result.error:
                        print(f"⚠️ {slug} returned error: {result.error}")
                        continue
                    
                    if isinstance(result, dict):
                        if 'error' in result and result['error']:
                            print(f"⚠️ {slug} returned error: {result['error']}")
                            continue
                        if 'status' in result and result['status'] != 'success':
                            print(f"⚠️ {slug} returned status: {result['status']}")
                            continue
                        if not result or len(result) == 0:
                            print(f"⚠️ {slug} returned empty result")
                            continue
                        
                        # Check if result has meaningful data
                        if 'data' in result:
                            data = result['data']
                            if isinstance(data, dict):
                                if 'response_data' in data:
                                    response = data['response_data']
                                    # Check if we have actual content
                                    has_content = False
                                    if 'organic_results' in response and len(response['organic_results']) > 0:
                                        has_content = True
                                    elif 'results' in response and len(response['results']) > 0:
                                        has_content = True
                                    elif 'instant_answer' in response:
                                        has_content = True
                                    
                                    if not has_content:
                                        print(f"⚠️ {slug} returned no meaningful content")
                                        continue
                                else:
                                    print(f"⚠️ {slug} returned no response_data")
                                    continue
                            else:
                                print(f"⚠️ {slug} returned invalid data format")
                                continue
                        else:
                            print(f"⚠️ {slug} returned no data field")
                            continue
                    
                    print(f"✅ First line search successful with {slug}")
                    
                    # Quick debug: Show a sample of what we got
                    if isinstance(result, dict) and 'data' in result:
                        data = result['data']
                        if isinstance(data, dict) and 'response_data' in data:
                            response = data['response_data']
                            if 'organic_results' in response and len(response['organic_results']) > 0:
                                first_result = response['organic_results'][0]
                                print(f"   🎯 Sample organic result: {first_result}")
                            elif 'results' in response and len(response['results']) > 0:
                                first_result = response['results'][0]
                                print(f"   🎯 Sample result: {first_result}")
                    
                    # Extract first line suggestions
                    first_lines = self._extract_first_lines(result, email_type)
                    if first_lines:
                        return first_lines[:8]  # Return top 8 first lines
                    else:
                        print(f"⚠️ {slug} returned no extractable first lines")
                        
                except Exception as slug_error:
                    print(f"⚠️ {slug} failed: {slug_error}")
                    continue
            
            # If all searches fail, return empty list (no fallback)
            print("⚠️ All first line searches failed, returning empty list")
            return []
            
        except Exception as e:
            print(f"❌ Search for first lines failed: {e}")
            return []
    
    def _search_subject_line_ideas(self, user_id: str, email_type: str, context: str = "") -> List[str]:
        """Search for subject line ideas based on email type and context"""
        try:
            # Build context-aware query
            context_terms = ""
            if context:
                words = context.split()[:10]
                context_terms = " ".join(words)
            
            query = f"professional email subject line {email_type} {context_terms} examples natural conversational"
            
            # Use discovered search slugs or fallback to defaults
            if hasattr(self, 'available_search_slugs') and self.available_search_slugs:
                search_slugs = self.available_search_slugs
                print(f"🔍 Using discovered search slugs: {search_slugs}")
            else:
                search_slugs = ["COMPOSIO_SEARCH_SEARCH", "COMPOSIO_SEARCH_DUCK_DUCK_GO_SEARCH", "COMPOSIO_SEARCH_GOOGLE_SEARCH"]
                print(f"🔍 Using fallback search slugs: {search_slugs}")
            
            for slug in search_slugs:
                try:
                    print(f"🔍 Trying subject line search with slug: {slug}")
                    
                    # Add search limits for faster results
                    search_args = {
                        "query": query,
                        "max_results": 3,  # Limit to 3 results for speed
                        "include_ads": False,  # Exclude ads
                        "include_instant_answer": True,  # Include text summaries
                        "region": "us",  # Limit region for faster results
                        "time": "y"  # Limit to last year
                    }
                    
                    result = self.composio.tools.execute(
                        user_id=user_id,
                        slug=slug,
                        arguments=search_args
                    )
                    
                    print(f"   📊 Result type: {type(result)}")
                    
                    # Debug: Show result structure
                    if isinstance(result, dict):
                        print(f"   🔍 Result keys: {list(result.keys())}")
                        if 'data' in result:
                            data = result['data']
                            print(f"   📋 Data type: {type(data)}")
                            if isinstance(data, dict):
                                print(f"   📋 Data keys: {list(data.keys())}")
                                if 'response_data' in data:
                                    response = data['response_data']
                                    print(f"   📋 Response keys: {list(response.keys())}")
                                    if 'results' in response:
                                        print(f"   📋 Results count: {len(response['results'])}")
                                        if len(response['results']) > 0:
                                            first_result = response['results'][0]
                                            print(f"   📋 First result keys: {list(first_result.keys())}")
                    
                    # Check for errors in result
                    if hasattr(result, 'error') and result.error:
                        print(f"⚠️ {slug} returned error: {result.error}")
                        continue
                    
                    if isinstance(result, dict):
                        if 'error' in result and result['error']:
                            print(f"⚠️ {slug} returned error: {result['error']}")
                            continue
                        if 'status' in result and result['status'] != 'success':
                            print(f"⚠️ {slug} returned status: {result['status']}")
                            continue
                        if not result or len(result) == 0:
                            print(f"⚠️ {slug} returned empty result")
                            continue
                        
                        # Check if result has meaningful data
                        if 'data' in result:
                            data = result['data']
                            if isinstance(data, dict):
                                if 'response_data' in data:
                                    response = data['response_data']
                                    # Check if we have actual content
                                    has_content = False
                                    if 'organic_results' in response and len(response['organic_results']) > 0:
                                        has_content = True
                                    elif 'results' in response and len(response['results']) > 0:
                                        has_content = True
                                    elif 'instant_answer' in response:
                                        has_content = True
                                    
                                    if not has_content:
                                        print(f"⚠️ {slug} returned no meaningful content")
                                        continue
                                else:
                                    print(f"⚠️ {slug} returned no response_data")
                                    continue
                            else:
                                print(f"⚠️ {slug} returned invalid data format")
                                continue
                        else:
                            print(f"⚠️ {slug} returned no data field")
                            continue
                    
                    print(f"✅ Subject line search successful with {slug}")
                    
                    # Quick debug: Show a sample of what we got
                    if isinstance(result, dict) and 'data' in result:
                        data = result['data']
                        if isinstance(data, dict) and 'response_data' in data:
                            response = data['response_data']
                            if 'organic_results' in response and len(response['organic_results']) > 0:
                                first_result = response['organic_results'][0]
                                print(f"   🎯 Sample organic result: {first_result}")
                            elif 'results' in response and len(response['results']) > 0:
                                first_result = response['results'][0]
                                print(f"   🎯 Sample result: {first_result}")
                    
                    # Extract subject line ideas
                    subject_lines = self._extract_subject_lines(result, email_type)
                    if subject_lines:
                        return subject_lines[:8]  # Return top 8 subject lines
                    else:
                        print(f"⚠️ {slug} returned no extractable subject lines")
                        
                except Exception as slug_error:
                    print(f"⚠️ {slug} failed: {slug_error}")
                    continue
            
            # If all searches fail, return empty list (no fallback)
            print("⚠️ All subject line searches failed, returning empty list")
            return []
            
        except Exception as e:
            print(f"❌ Search for subject lines failed: {e}")
            return []
    
    def _search_magical_words(self, user_id: str, email_type: str, context: str = "") -> List[str]:
        """Search for magical words/phrases that make emails personal"""
        try:
            # Build context-aware query
            context_terms = ""
            if context:
                words = context.split()[:10]
                context_terms = " ".join(words)
            
            query = f"personal email phrases magical words {email_type} {context_terms} connection engagement"
            
            # Use discovered search slugs or fallback to defaults
            if hasattr(self, 'available_search_slugs') and self.available_search_slugs:
                search_slugs = self.available_search_slugs
                print(f"🔍 Using discovered search slugs: {search_slugs}")
            else:
                search_slugs = ["COMPOSIO_SEARCH_SEARCH", "COMPOSIO_SEARCH_DUCK_DUCK_GO_SEARCH", "COMPOSIO_SEARCH_GOOGLE_SEARCH"]
                print(f"🔍 Using fallback search slugs: {search_slugs}")
            
            for slug in search_slugs:
                try:
                    print(f"🔍 Trying magical words search with slug: {slug}")
                    
                    # Add search limits for faster results
                    search_args = {
                        "query": query,
                        "max_results": 3,  # Limit to 3 results for speed
                        "include_ads": False,  # Exclude ads
                        "include_instant_answer": True,  # Include text summaries
                        "region": "us",  # Limit region for faster results
                        "time": "y"  # Limit to last year
                    }
                    
                    result = self.composio.tools.execute(
                        user_id=user_id,
                        slug=slug,
                        arguments=search_args
                    )
                    
                    print(f"   📊 Result type: {type(result)}")
                    
                    # Debug: Show result structure
                    if isinstance(result, dict):
                        print(f"   🔍 Result keys: {list(result.keys())}")
                        if 'data' in result:
                            data = result['data']
                            print(f"   📋 Data type: {type(data)}")
                            if isinstance(data, dict):
                                print(f"   📋 Data keys: {list(data.keys())}")
                                if 'response_data' in data:
                                    response = data['response_data']
                                    print(f"   📋 Response keys: {list(response.keys())}")
                                    if 'results' in response:
                                        print(f"   📋 Results count: {len(response['results'])}")
                                        if len(response['results']) > 0:
                                            first_result = response['results'][0]
                                            print(f"   📋 First result keys: {list(first_result.keys())}")
                    
                    # Check for errors in result
                    if hasattr(result, 'error') and result.error:
                        print(f"⚠️ {slug} returned error: {result.error}")
                        continue
                    
                    if isinstance(result, dict):
                        if 'error' in result and result['error']:
                            print(f"⚠️ {slug} returned error: {result['error']}")
                            continue
                        if 'status' in result and result['status'] != 'success':
                            print(f"⚠️ {slug} returned status: {result['status']}")
                            continue
                        if not result or len(result) == 0:
                            print(f"⚠️ {slug} returned empty result")
                            continue
                        
                        # Check if result has meaningful data
                        if 'data' in result:
                            data = result['data']
                            if isinstance(data, dict):
                                if 'response_data' in data:
                                    response = data['response_data']
                                    # Check if we have actual content
                                    has_content = False
                                    if 'organic_results' in response and len(response['organic_results']) > 0:
                                        has_content = True
                                    elif 'results' in response and len(response['results']) > 0:
                                        has_content = True
                                    elif 'instant_answer' in response:
                                        has_content = True
                                    
                                    if not has_content:
                                        print(f"⚠️ {slug} returned no meaningful content")
                                        continue
                                else:
                                    print(f"⚠️ {slug} returned no response_data")
                                    continue
                            else:
                                print(f"⚠️ {slug} returned invalid data format")
                                continue
                        else:
                            print(f"⚠️ {slug} returned no data field")
                            continue
                    
                    print(f"✅ Magical words search successful with {slug}")
                    
                    # Quick debug: Show a sample of what we got
                    if isinstance(result, dict) and 'data' in result:
                        data = result['data']
                        if isinstance(data, dict) and 'response_data' in data:
                            response = data['response_data']
                            if 'organic_results' in response and len(response['organic_results']) > 0:
                                first_result = response['organic_results'][0]
                                print(f"   🎯 Sample organic result: {first_result}")
                            elif 'results' in response and len(response['results']) > 0:
                                first_result = response['results'][0]
                                print(f"   🎯 Sample result: {first_result}")
                    
                    # Extract magical words/phrases
                    magical_words = self._extract_magical_words(result, email_type)
                    if magical_words:
                        return magical_words[:6]  # Return top 6 magical words
                    else:
                        print(f"⚠️ {slug} returned no extractable magical words")
                        
                except Exception as slug_error:
                    print(f"⚠️ {slug} failed: {slug_error}")
                    continue
            
            # If all searches fail, return empty list (no fallback)
            print("⚠️ All magical words searches failed, returning empty list")
            return []
            
        except Exception as e:
            print(f"❌ Search for magical words failed: {e}")
            return []
    
    def _extract_writing_tips(self, search_result) -> List[str]:
        """Extract writing tips from search results"""
        tips = []
        try:
            print(f"🔍 Extracting writing tips from search result type: {type(search_result)}")
            
            # Handle different response formats
            if hasattr(search_result, 'data') and search_result.data:
                print("✅ Using search_result.data format")
                for item in search_result.data[:5]:
                    if hasattr(item, 'text'):
                        tips.append(item.text[:100] + "...")
            elif isinstance(search_result, dict):
                print("✅ Using dict format")
                
                # Try to extract from different data structures
                if 'data' in search_result and search_result['data']:
                    data = search_result['data']
                    print(f"   📋 Processing data with keys: {list(data.keys())}")
                    
                    if isinstance(data, dict) and 'response_data' in data:
                        # Handle DuckDuckGo style response
                        response_data = data['response_data']
                        print(f"   📋 Processing response_data with keys: {list(response_data.keys())}")
                        
                        # Check for organic_results first (most relevant for search)
                        if 'organic_results' in response_data:
                            organic_results = response_data['organic_results']
                            print(f"   📋 Found {len(organic_results)} organic results")
                            
                            for i, result in enumerate(organic_results[:3]):
                                print(f"   📋 Organic result {i+1} keys: {list(result.keys())}")
                                
                                # Try to extract snippet, body, or title
                                for field in ['snippet', 'body', 'title', 'description']:
                                    if field in result and isinstance(result[field], str):
                                        content = result[field]
                                        if len(content) > 20:
                                            print(f"   📋 Found text in {field}: {content[:100]}...")
                                            clean_text = self._clean_html_text(content)
                                            if clean_text:
                                                tips.append(clean_text[:150] + "...")
                                                break
                        
                        # Fallback: check for 'results' as before
                        elif 'results' in response_data:
                            results = response_data['results']
                            print(f"   📋 Found {len(results)} results")
                            
                            for i, result in enumerate(results[:3]):
                                print(f"   📋 Result {i+1} keys: {list(result.keys())}")
                                
                                # Try different text fields
                                text_fields = ['body', 'text', 'title', 'description', 'snippet']
                                for field in text_fields:
                                    if field in result and result[field]:
                                        content = result[field]
                                        if isinstance(content, str) and len(content) > 20:
                                            print(f"   📋 Found text in {field}: {content[:100]}...")
                                            # Clean HTML and extract text
                                            clean_text = self._clean_html_text(content)
                                            if clean_text:
                                                tips.append(clean_text[:150] + "...")
                                                break
                        
                        # Fallback: check for 'instant_answer'
                        elif 'instant_answer' in response_data:
                            instant = response_data['instant_answer']
                            print(f"   📋 Processing instant_answer with keys: {list(instant.keys())}")
                            if isinstance(instant, dict) and 'text' in instant:
                                tips.append(instant['text'][:150] + "...")
                        
                        # Also try to extract from any other text fields
                        for key, value in response_data.items():
                            if isinstance(value, str) and len(value) > 20:
                                if any(word in value.lower() for word in ['tip', 'advice', 'best practice', 'recommendation', 'email', 'communication']):
                                    clean_text = self._clean_html_text(value)
                                    if clean_text:
                                        tips.append(clean_text[:150] + "...")
                    else:
                        # Handle other data formats
                        print(f"   📋 Processing other data format")
                        for item in data[:5]:
                            if isinstance(item, dict) and 'text' in item:
                                tips.append(item['text'][:100] + "...")
                            elif isinstance(item, str):
                                tips.append(item[:100] + "...")
                
                elif 'content' in search_result:
                    content = search_result['content']
                    if isinstance(content, str):
                        lines = content.split('\n')
                        for line in lines:
                            if any(keyword in line.lower() for keyword in ['tip', 'advice', 'best practice', 'recommendation']):
                                tips.append(line.strip())
            
            elif isinstance(search_result, str):
                print("✅ Using string format")
                lines = search_result.split('\n')
                for line in lines:
                    if any(keyword in line.lower() for keyword in ['tip', 'advice', 'best practice', 'recommendation']):
                        tips.append(line.strip())
            
            print(f"📝 Extracted {len(tips)} writing tips")
            
            # Fallback tips if extraction fails
            if not tips:
                print("⚠️ No tips extracted, using fallback")
                tips = [
                    "Keep emails concise and focused",
                    "Use a friendly but professional tone",
                    "Personalize based on recipient's context",
                    "End with a clear call to action",
                    "Proofread before sending"
                ]
            
        except Exception as e:
            print(f"⚠️ Error extracting writing tips: {e}")
            tips = ["Keep it simple and personal", "Be direct and clear"]
        
        return tips
    
    def _extract_first_lines(self, search_result, email_type: str) -> List[str]:
        """Extract first line suggestions from search results"""
        first_lines = []
        try:
            print(f"🔍 Extracting first lines from search result type: {type(search_result)}")
            
            if isinstance(search_result, dict) and 'data' in search_result:
                data = search_result['data']
                if isinstance(data, dict) and 'response_data' in data:
                    response_data = data['response_data']
                    
                    # Check for organic_results first
                    if 'organic_results' in response_data:
                        organic_results = response_data['organic_results']
                        print(f"   📋 Processing {len(organic_results)} organic results for first lines")
                        
                        for i, result in enumerate(organic_results[:5]):
                            print(f"   📋 Processing result {i+1}: {result.get('title', 'No title')[:50]}...")
                            
                            # PRIORITY 1: Extract from snippet (main content)
                            if 'snippet' in result and isinstance(result['snippet'], str):
                                snippet_lines = self._extract_first_lines_from_text(result['snippet'])
                                first_lines.extend(snippet_lines)
                                print(f"   📋 Extracted {len(snippet_lines)} lines from snippet")
                            
                            # PRIORITY 2: Only extract from title if snippet didn't give enough content
                            if len(first_lines) < 3 and 'title' in result and isinstance(result['title'], str):
                                title_lines = self._extract_first_lines_from_text(result['title'])
                                first_lines.extend(title_lines)
                                print(f"   📋 Extracted {len(title_lines)} lines from title")
                            
                            # PRIORITY 3: Only extract from description if still need more content
                            if len(first_lines) < 3 and 'description' in result and isinstance(result['description'], str):
                                desc_lines = self._extract_first_lines_from_text(result['description'])
                                first_lines.extend(desc_lines)
                                print(f"   📋 Extracted {len(desc_lines)} lines from description")
                            
                            # Stop if we have enough content
                            if len(first_lines) >= 8:
                                break
                    
                    # Fallback to results
                    elif 'results' in response_data:
                        results = response_data['results']
                        for item in results[:8]:
                            if hasattr(item, 'text'):
                                text = item.text
                                text_lines = self._extract_first_lines_from_text(text)
                                first_lines.extend(text_lines)
            
            # Remove duplicates and clean up
            unique_lines = []
            for line in first_lines:
                if line not in unique_lines and len(line) > 5:
                    unique_lines.append(line)
            
            first_lines = unique_lines[:8]  # Limit to top 8
            
            # Return empty list if no extraction (no fallback)
            if not first_lines:
                print("⚠️ No first lines extracted, returning empty list")
            else:
                print(f"📝 Extracted {len(first_lines)} first lines")
                
        except Exception as e:
            print(f"⚠️ Error extracting first lines: {e}")
            first_lines = []
        
        return first_lines
    
    def _extract_first_lines_from_text(self, text: str) -> List[str]:
        """Extract first line suggestions from specific text"""
        lines = []
        try:
            if not text or not isinstance(text, str):
                return lines
            
            # Clean the text
            clean_text = self._clean_html_text(text)
            if not clean_text:
                return lines
            
            # Split into sentences and look for opening patterns
            sentences = clean_text.split('.')
            
            # Define opening line patterns
            opening_patterns = [
                'hi', 'hello', 'hey', 'good morning', 'good afternoon', 'good evening',
                'hope you', 'hope this', 'hope your', 'hope all', 'hope everything',
                'thanks for', 'thank you for', 'appreciate', 'i appreciate',
                'quick', 'quick question', 'quick message', 'quick note',
                'just', 'just wanted', 'just checking', 'just following',
                'following up', 'following up on', 'checking in', 'checking in on',
                'i noticed', 'i saw', 'i came across', 'i found',
                'congratulations', 'congrats', 'great work', 'amazing work',
                'i love', 'i really like', 'i enjoy', 'i appreciate'
            ]
            
            for sentence in sentences:
                sentence = sentence.strip()
                if len(sentence) > 8 and len(sentence) < 100:  # Reasonable length for opening
                    sentence_lower = sentence.lower()
                    
                    # Check if sentence matches opening patterns
                    if any(pattern in sentence_lower for pattern in opening_patterns):
                        # Clean up the sentence
                        clean_sentence = sentence.strip()
                        if not clean_sentence.endswith('.'):
                            clean_sentence += '.'
                        lines.append(clean_sentence)
                    
                    # Also look for sentences that start with common opening words
                    elif any(sentence_lower.startswith(word) for word in ['hi', 'hello', 'hey', 'thanks', 'quick', 'just']):
                        clean_sentence = sentence.strip()
                        if not clean_sentence.endswith('.'):
                            clean_sentence += '.'
                        lines.append(clean_sentence)
            
            # If no specific opening lines found, extract general advice from the text
            if not lines:
                # Look for content that suggests opening line strategies
                if 'opening' in clean_text.lower() or 'greeting' in clean_text.lower():
                    # Extract specific examples mentioned in the text
                    words = clean_text.split()
                    for i, word in enumerate(words):
                        if word.lower() in ['hi', 'hello', 'hey', 'thanks', 'quick']:
                            # Try to get the full phrase
                            phrase = ' '.join(words[i:i+5])  # Get next 5 words
                            if len(phrase) > 3 and len(phrase) < 50:
                                lines.append(phrase.strip() + '.')
                
                # If still no lines, create advice based on content
                if not lines:
                    if 'personal' in clean_text.lower():
                        lines.append("Start with a personal greeting.")
                    elif 'professional' in clean_text.lower():
                        lines.append("Use a professional but warm opening.")
                    elif 'conversational' in clean_text.lower():
                        lines.append("Make it conversational and engaging.")
            
        except Exception as e:
            print(f"⚠️ Error extracting first lines from text: {e}")
        
        return lines
    
    def _extract_subject_lines(self, search_result, email_type: str) -> List[str]:
        """Extract subject line ideas from search results"""
        subject_lines = []
        try:
            print(f"🔍 Extracting subject lines from search result type: {type(search_result)}")
            
            if isinstance(search_result, dict) and 'data' in search_result:
                data = search_result['data']
                if isinstance(data, dict) and 'response_data' in data:
                    response_data = data['response_data']
                    
                    # Check for organic_results first
                    if 'organic_results' in response_data:
                        organic_results = response_data['organic_results']
                        print(f"   📋 Processing {len(organic_results)} organic results for subject lines")
                        
                        for i, result in enumerate(organic_results[:5]):
                            print(f"   📋 Processing result {i+1}: {result.get('title', 'No title')[:50]}...")
                            
                            # PRIORITY 1: Extract from snippet (main content)
                            if 'snippet' in result and isinstance(result['snippet'], str):
                                snippet_lines = self._extract_subject_lines_from_text(result['snippet'])
                                subject_lines.extend(snippet_lines)
                                print(f"   📋 Extracted {len(snippet_lines)} lines from snippet")
                            
                            # PRIORITY 2: Only extract from title if snippet didn't give enough content
                            if len(subject_lines) < 3 and 'title' in result and isinstance(result['title'], str):
                                title_lines = self._extract_subject_lines_from_text(result['title'])
                                subject_lines.extend(title_lines)
                                print(f"   📋 Extracted {len(title_lines)} lines from title")
                            
                            # PRIORITY 3: Only extract from description if still need more content
                            if len(subject_lines) < 3 and 'description' in result and isinstance(result['description'], str):
                                desc_lines = self._extract_subject_lines_from_text(result['description'])
                                subject_lines.extend(desc_lines)
                                print(f"   📋 Extracted {len(desc_lines)} lines from description")
                            
                            # Stop if we have enough content
                            if len(subject_lines) >= 8:
                                break
                    
                    # Fallback to results
                    elif 'results' in response_data:
                        results = response_data['results']
                        for item in results[:8]:
                            if hasattr(item, 'text'):
                                text = item.text
                                text_lines = self._extract_subject_lines_from_text(text)
                                subject_lines.extend(text_lines)
            
            # Remove duplicates and clean up
            unique_lines = []
            for line in subject_lines:
                if line not in unique_lines and len(line) > 3:
                    unique_lines.append(line)
            
            subject_lines = unique_lines[:8]  # Limit to top 8
            
            # Return empty list if no extraction (no fallback)
            if not subject_lines:
                print("⚠️ No subject lines extracted, returning empty list")
            else:
                print(f"📝 Extracted {len(subject_lines)} subject lines")
                
        except Exception as e:
            print(f"⚠️ Error extracting subject lines: {e}")
            subject_lines = []
        
        return subject_lines
    
    def _extract_subject_lines_from_text(self, text: str) -> List[str]:
        """Extract subject line ideas from specific text"""
        lines = []
        try:
            if not text or not isinstance(text, str):
                return lines
            
            # Clean the text
            clean_text = self._clean_html_text(text)
            if not clean_text:
                return lines
            
            # Split into lines and look for subject line patterns
            text_lines = clean_text.split('\n')
            
            # Define subject line patterns
            subject_patterns = [
                'question', 'follow', 'connect', 'message', 'update', 'quick', 'meeting', 'call',
                'proposal', 'idea', 'collaboration', 'partnership', 'opportunity', 'solution',
                'help', 'advice', 'feedback', 'discussion', 'conversation', 'introduction',
                'invitation', 'request', 'suggestion', 'recommendation', 'insight', 'thought',
                'check', 'review', 'analysis', 'report', 'summary', 'overview', 'plan'
            ]
            
            for line in text_lines:
                line = line.strip()
                if len(line) > 3 and len(line) < 80:  # Reasonable length for subject
                    line_lower = line.lower()
                    
                    # Check if line matches subject patterns
                    if any(pattern in line_lower for pattern in subject_patterns):
                        # Clean up the line
                        clean_line = line.strip()
                        lines.append(clean_line)
                    
                    # Also look for lines that start with common subject words
                    elif any(line_lower.startswith(word) for word in ['quick', 'follow', 'connect', 'meeting', 'call', 'question']):
                        clean_line = line.strip()
                        lines.append(clean_line)
                    
                    # Look for lines that contain email-related keywords
                    elif any(word in line_lower for word in ['email', 'subject', 'line', 'title', 'heading']):
                        clean_line = line.strip()
                        lines.append(clean_line)
            
            # If no specific lines found, create advice based on content
            if not lines:
                # Look for content that suggests subject line strategies
                if 'cold email' in clean_text.lower():
                    lines.extend([
                        "Use curiosity-driven subject lines",
                        "Include specific numbers or results",
                        "Mention mutual connections",
                        "Ask thought-provoking questions"
                    ])
                elif 'professional' in clean_text.lower():
                    lines.extend([
                        "Keep it concise and clear",
                        "Use action-oriented language",
                        "Include relevant keywords",
                        "Avoid spam trigger words"
                    ])
                elif 'engagement' in clean_text.lower():
                    lines.extend([
                        "Create urgency without being pushy",
                        "Use personalization elements",
                        "Include social proof indicators",
                        "Make it benefit-focused"
                    ])
                elif 'effective' in clean_text.lower() or 'compelling' in clean_text.lower():
                    lines.extend([
                        "Make it relevant to the recipient",
                        "Use specific and actionable language",
                        "Include a clear value proposition",
                        "Keep it under 50 characters"
                    ])
            
        except Exception as e:
            print(f"⚠️ Error extracting subject lines from text: {e}")
        
        return lines
    
    def _extract_magical_words(self, search_result, email_type: str) -> List[str]:
        """Extract magical words/phrases from search results"""
        magical_words = []
        try:
            print(f"🔍 Extracting magical words from search result type: {type(search_result)}")
            
            if isinstance(search_result, dict) and 'data' in search_result:
                data = search_result['data']
                if isinstance(data, dict) and 'response_data' in data:
                    response_data = data['response_data']
                    
                    # Check for organic_results first
                    if 'organic_results' in response_data:
                        organic_results = response_data['organic_results']
                        print(f"   📋 Processing {len(organic_results)} organic results for magical words")
                        
                        for i, result in enumerate(organic_results[:5]):
                            print(f"   📋 Processing result {i+1}: {result.get('title', 'No title')[:50]}...")
                            
                            # PRIORITY 1: Extract from snippet (main content)
                            if 'snippet' in result and isinstance(result['snippet'], str):
                                snippet_words = self._extract_magical_words_from_text(result['snippet'])
                                magical_words.extend(snippet_words)
                                print(f"   📋 Extracted {len(snippet_words)} words from snippet")
                            
                            # PRIORITY 2: Only extract from title if snippet didn't give enough content
                            if len(magical_words) < 3 and 'title' in result and isinstance(result['title'], str):
                                title_words = self._extract_magical_words_from_text(result['title'])
                                magical_words.extend(title_words)
                                print(f"   📋 Extracted {len(title_words)} words from title")
                            
                            # PRIORITY 3: Only extract from description if still need more content
                            if len(magical_words) < 3 and 'description' in result and isinstance(result['description'], str):
                                desc_words = self._extract_magical_words_from_text(result['description'])
                                magical_words.extend(desc_words)
                                print(f"   📋 Extracted {len(desc_words)} words from description")
                            
                            # Stop if we have enough content
                            if len(magical_words) >= 10:
                                break
                    
                    # Fallback to results
                    elif 'results' in response_data:
                        results = response_data['results']
                        for item in results[:6]:
                            if hasattr(item, 'text'):
                                text = item.text
                                text_words = self._extract_magical_words_from_text(text)
                                magical_words.extend(text_words)
            
            # Remove duplicates and clean up
            unique_words = []
            for word in magical_words:
                if word not in unique_words and len(word) > 2:
                    unique_words.append(word)
            
            magical_words = unique_words[:8]  # Limit to top 8
            
            # Return empty list if no extraction (no fallback)
            if not magical_words:
                print("⚠️ No magical words extracted, returning empty list")
            else:
                print(f"📝 Extracted {len(magical_words)} magical words: {magical_words}")
                
        except Exception as e:
            print(f"⚠️ Error extracting magical words: {e}")
            magical_words = []
        
        return magical_words
    
    def _extract_magical_words_from_text(self, text: str) -> List[str]:
        """Extract magical words from a specific text"""
        words = []
        try:
            if not text or not isinstance(text, str):
                return words
            
            # Clean the text
            clean_text = self._clean_html_text(text)
            if not clean_text:
                return words
            
            # Split into words and process
            text_words = clean_text.split()
            
            # Define magical word patterns (more comprehensive)
            magical_patterns = [
                # Emotional/Engaging words
                'amazing', 'incredible', 'powerful', 'transform', 'breakthrough', 'revolutionary',
                'innovative', 'cutting-edge', 'game-changing', 'disruptive', 'next-generation',
                'premium', 'exclusive', 'limited', 'special', 'unique', 'proven', 'tested',
                
                # Business/Professional words
                'collaboration', 'partnership', 'opportunity', 'growth', 'success', 'results',
                'efficiency', 'productivity', 'optimization', 'strategy', 'vision', 'mission',
                'expertise', 'experience', 'knowledge', 'insights', 'perspective', 'approach',
                
                # Action/Engagement words
                'discover', 'explore', 'unlock', 'achieve', 'reach', 'exceed', 'surpass',
                'leverage', 'harness', 'maximize', 'minimize', 'streamline', 'accelerate',
                
                # Value/Outcome words
                'value', 'benefit', 'advantage', 'solution', 'answer', 'fix', 'resolve',
                'improve', 'enhance', 'boost', 'increase', 'reduce', 'eliminate', 'prevent',
                
                # Connection/Relationship words
                'connect', 'engage', 'involve', 'include', 'welcome', 'invite', 'join',
                'participate', 'contribute', 'share', 'collaborate', 'partner', 'team',
                
                # Time/Urgency words
                'now', 'today', 'immediate', 'quick', 'fast', 'rapid', 'swift', 'urgent',
                'critical', 'important', 'essential', 'vital', 'crucial', 'key'
            ]
            
            # Extract words that match patterns
            for word in text_words:
                word_clean = word.strip('.,!?;:()[]{}"\'').lower()
                if len(word_clean) > 2 and len(word_clean) < 20:
                    # Check if word matches any magical pattern
                    if any(pattern in word_clean for pattern in magical_patterns):
                        words.append(word_clean)
                    # Also check for compound words with common business terms
                    elif any(term in word_clean for term in ['work', 'project', 'company', 'business', 'team', 'goal']):
                        words.append(word_clean)
            
            # If no specific words found, create advice based on content
            if not words:
                # Look for content that suggests emotional or engaging strategies
                if 'emotional' in clean_text.lower() or 'feelings' in clean_text.lower():
                    words.extend([
                        "Use emotional triggers",
                        "Build personal rapport",
                        "Create memorable experiences",
                        "Establish trust and reliability"
                    ])
                elif 'engagement' in clean_text.lower() or 'response' in clean_text.lower():
                    words.extend([
                        "Focus on value delivery",
                        "Use personalized language",
                        "Include social proof",
                        "Create urgency naturally"
                    ])
                elif 'professional' in clean_text.lower() or 'business' in clean_text.lower():
                    words.extend([
                        "Maintain professional tone",
                        "Use industry-specific terms",
                        "Include relevant metrics",
                        "Show expertise and credibility"
                    ])
            
        except Exception as e:
            print(f"⚠️ Error extracting magical words from text: {e}")
        
        return words
    
    def create_enhanced_prompt(self, user_prompt: str, research_results: Dict[str, Any]) -> str:
        """Create an enhanced prompt using research results as instructions for Gemini"""
        try:
            # Get research data
            first_lines = research_results.get('first_line_suggestions', [])
            subject_lines = research_results.get('subject_line_ideas', [])
            magical_words = research_results.get('magical_words', [])
            writing_tips = research_results.get('writing_tips', [])
            
            # Create a more instructional prompt that combines research + context
            enhanced_prompt = f"""
You are an expert email copywriter. You will receive Notion context about a platform called Sendlume.
Your task is to write a compelling cold email that combines RESEARCH ADVICE + CONTEXT INFORMATION.

ORIGINAL REQUEST: {user_prompt}

🔍 RESEARCH ADVICE (HOW TO WRITE - Follow these techniques):

📧 SUBJECT LINE STRATEGIES:
{chr(10).join([f"• {line}" for line in subject_lines[:5]]) if subject_lines else "• Use curiosity-driven, benefit-focused subject lines"}

👋 OPENING LINE APPROACHES:
{chr(10).join([f"• {line}" for line in first_lines[:5]]) if first_lines else "• Start with personal, engaging openings that address pain points"}

✨ MAGICAL WORDS TO USE:
{chr(10).join([f"• {word}" for word in magical_words[:6]]) if magical_words else "• Use emotional, engaging, and professional language naturally"}

💡 WRITING PRINCIPLES:
{chr(10).join([f"• {tip}" for tip in writing_tips[:4]]) if writing_tips else "• Write professionally yet conversationally, focus on value delivery"}

📋 CONTEXT INTEGRATION (WHAT TO WRITE ABOUT - Use this information):

IMPORTANT: When you receive the Notion context about the platform, you MUST:
1. Use the platform name mentioned in the context specifically
2. Include actual features mentioned in the context
3. Reference competitive advantages from the context
4. Use the exact value propositions provided
5. Mention specific capabilities

📝 EMAIL STRUCTURE REQUIREMENTS:
1. Start with an engaging opening line (use research advice above)
2. Introduce Sendlume specifically (use context information)
3. Address pain points the recipient likely faces
4. Use magical words naturally throughout (from research)
5. End with a clear call-to-action.
6. Keep it under 150 words total
7. Make it personal and conversational, not salesy
8. Follow cold mail Formatting like Bold, Use Points, etc.

🎯 TONE: Professional but warm, confident but not pushy
📏 LENGTH: Maximum 150 words
🚫 AVOID: Generic language, hard selling, long paragraphs

⚠️ CRITICAL: You will receive Notion context about Sendlume. Use that context to write about Sendlume specifically, not generic AI platforms. Combine the research advice above with the context information to create a Sendlume-focused cold email.

Write the complete email now, incorporating both the research advice (HOW) and the context information (WHAT) naturally.
"""
            return enhanced_prompt
            
        except Exception as e:
            print(f"⚠️ Error creating enhanced prompt: {e}")
            return user_prompt  # Return original if enhancement fails
