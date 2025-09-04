import os
import json
import time
import asyncio
from typing import Dict, List, Any, Optional
from datetime import datetime
# Flask imports removed - this file only contains utility functions
import requests
from composio import Composio
# Routes moved to routes.py - will be imported in main()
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
# API Keys loaded from .env file

# Configuration
CONFIG = {
    "SUPPORTED_APPS": ["notion"],
    "AUTH_CONFIG_IDS": {
        # ✅ GREAT! You've started adding auth config IDs
        # 🔧 Fix: Add quotes around auth config IDs and complete the setup
        # 📖 Guide: https://docs.composio.dev/docs/custom-auth-configs
        "notion": "ac_HNnMMq5ZoIad",                 # ⚠️ TODO: Add your Notion auth config ID
        #
        # To get missing auth config IDs:
        # 1. Visit https://app.composio.dev/apps
        # 2. Click on Notion → "Setup Integration" 
        # 3. Choose OAuth2 → Configure → Copy auth config ID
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

# ============================================================================
# INTELLIGENT CONTEXT MANAGEMENT CONSTANTS
# ============================================================================
# Optimized for preventing "Lost-in-the-Middle" syndrome
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
TOP_K_CONTEXT_CHUNKS = 20  # INCREASED: Use ALL your 20+ pages of content
MAX_CONTEXT_CHARS = 10000   # INCREASED: Allow much more context
CONTEXT_CHUNK_SIZE = 800   # INCREASED: Better chunk size
CONTEXT_CHUNK_OVERLAP = 100 # INCREASED: Better overlap for context
MIN_SIMILARITY_THRESHOLD = 0.2  # LOWERED: Include more relevant content
CONTEXT_PLACEMENT = "END"  # Place context at END of prompt (not middle)
MAX_PROMPT_LENGTH = 10000  # INCREASED: Allow longer prompts for better emails
CONTEXT_PRIORITY_WEIGHTS = {
    "user_prompt": 0.9,      # User's request is highest priority
    "writing_style": 0.8,    # Writing style is very important
    "notion_data": 0.9,      # Notion data is important
    "pdf_content": 0.9,      # PDF content is moderately important
    "email_template": 0.5,   # Email template is least important
}

# Set up API keys from environment variables
openai.api_key = os.getenv("OPENAI_API_KEY")
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# Flask app and CORS configuration moved to app.py
# This file only contains utility functions and classes

# External Node API configuration (for analysis storage and email)
# Load from .env file (standard practice)
from dotenv import load_dotenv
load_dotenv()  # Load .env file automatically

NODE_API_BASE = os.getenv("NODE_API_BASE", "https://sendlume-backend.vercel.app")
NODE_API_KEY = os.getenv("NODE_API_KEY", "")  # same as Node SERVICE_API_KEY

print(f"🔧 Python startup: NODE_API_BASE={NODE_API_BASE}")
print(f"🔧 Python startup: NODE_API_KEY set={bool(NODE_API_KEY)}")
print(f"🔧 Python startup: NODE_API_KEY value: '{NODE_API_KEY}'")
print(f"🔧 Python startup: NODE_API_KEY length: {len(NODE_API_KEY)}")

# Debug environment variables
print("🔍 Environment variables check:")
print(f"   COMPOSIO_API_KEY: {'Set' if os.getenv('COMPOSIO_API_KEY') else 'Missing'}")
print(f"   OPENAI_API_KEY: {'Set' if os.getenv('OPENAI_API_KEY') else 'Missing'}")
print(f"   GEMINI_API_KEY: {'Set' if os.getenv('GEMINI_API_KEY') else 'Missing'}")
print(f"   NODE_API_KEY: {'Set' if NODE_API_KEY else 'Missing'}")
print(f"   NODE_API_BASE: {'Set' if NODE_API_BASE else 'Missing'}")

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
        self.composio = Composio(api_key=os.getenv("COMPOSIO_API_KEY"))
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
        """Intelligent text chunking with semantic boundaries and priority scoring."""
        if not text:
            return []
        
        cleaned = text.strip()
        if not cleaned:
            return []
        
        # If text is short enough, return as single chunk
        if len(cleaned) <= chunk_size:
            return [{
                "text": cleaned, 
                "source": source, 
                "index": 0,
                "priority": CONTEXT_PRIORITY_WEIGHTS.get(source, 0.5),
                "length": len(cleaned)
            }]
        
        chunks: List[Dict[str, Any]] = []
        start = 0
        index = 0
        
        while start < len(cleaned):
            end = min(start + chunk_size, len(cleaned))
            
            # Try to find natural sentence boundaries
            if end < len(cleaned):
                # Look for sentence endings within the next 100 characters
                search_end = min(end + 100, len(cleaned))
                search_text = cleaned[end:search_end]
                
                # Find sentence boundaries (., !, ?)
                sentence_end = -1
                for i, char in enumerate(search_text):
                    if char in '.!?':
                        sentence_end = end + i + 1
                        break
                
                # If we found a sentence boundary, use it
                if sentence_end > end and sentence_end <= end + 100:
                    end = sentence_end
            
            chunk_text = cleaned[start:end].strip()
            
            # Skip empty chunks
            if not chunk_text:
                start = end
                continue
            
            # Calculate chunk priority based on source and content
            base_priority = CONTEXT_PRIORITY_WEIGHTS.get(source, 0.5)
            
            # Boost priority for chunks with key information
            content_boost = 0.0
            if any(keyword in chunk_text.lower() for keyword in ['important', 'key', 'critical', 'main', 'primary']):
                content_boost += 0.2
            if any(keyword in chunk_text.lower() for keyword in ['summary', 'conclusion', 'overview']):
                content_boost += 0.3
            
            final_priority = min(1.0, base_priority + content_boost)
            
            chunks.append({
                "text": chunk_text, 
                "source": source, 
                "index": index,
                "priority": final_priority,
                "length": len(chunk_text),
                "start_pos": start,
                "end_pos": end
            })
            
            if end >= len(cleaned):
                break
            
            # Move start position, ensuring we don't go backwards
            start = max(start + 1, end - overlap)
            index += 1
        
        return chunks

    def _embed_texts(self, texts: List[str]) -> np.ndarray:
        """Embed a list of texts to vectors (n, d)."""
        self._ensure_embedding_model()
        embeddings = self._embedding_model.encode(texts, normalize_embeddings=True)
        return np.array(embeddings)

    def _rank_relevant_chunks(self, query: str, chunks: List[Dict[str, Any]], top_k: int = TOP_K_CONTEXT_CHUNKS, max_chars: int = MAX_CONTEXT_CHARS) -> List[Dict[str, Any]]:
        """Intelligent context ranking with hybrid scoring and strategic selection."""
        if not chunks:
            return []
        
        try:
            # Step 1: Semantic similarity scoring using embeddings
            texts = [c["text"] for c in chunks]
            chunk_vecs = self._embed_texts(texts)
            query_vec = self._embed_texts([query])[0]
            
            # Cosine similarity scores
            semantic_scores = np.dot(chunk_vecs, query_vec)
            
            # Step 2: Hybrid scoring combining semantic similarity, priority, and content quality
            hybrid_scores = []
            for i, chunk in enumerate(chunks):
                semantic_score = float(semantic_scores[i])
                priority_score = chunk.get("priority", 0.5)
                content_quality = min(1.0, len(chunk["text"]) / 200.0)  # Prefer medium-length chunks
                
                # Combine scores with weights
                hybrid_score = (
                    semantic_score * 0.6 +      # Semantic relevance (60%)
                    priority_score * 0.3 +      # Source priority (30%)
                    content_quality * 0.1       # Content quality (10%)
                )
                
                # Apply similarity threshold
                if semantic_score < MIN_SIMILARITY_THRESHOLD:
                    hybrid_score *= 0.5  # Penalize low similarity
                
                hybrid_scores.append(hybrid_score)
            
            # Step 3: Rank by hybrid scores
            ranked = sorted(zip(chunks, hybrid_scores), key=lambda x: x[1], reverse=True)
            
            # Step 4: Strategic selection with diversity and budget constraints
            selected: List[Dict[str, Any]] = []
            total_chars = 0
            sources_used = set()
            
            for chunk, score in ranked:
                # Skip if we've reached character limit
                if total_chars + len(chunk["text"]) > max_chars:
                    continue
                
                # Skip if we've reached chunk limit
                if len(selected) >= top_k:
                    break
                
                # Ensure diversity by limiting chunks from same source
                source = chunk["source"]
                source_chunks = sum(1 for c in selected if c["source"] == source)
                max_per_source = max(2, top_k // 3)  # Max 2 chunks per source, or 1/3 of total
                
                if source_chunks >= max_per_source:
                    continue
                
                # Add chunk with enhanced metadata
                chunk_copy = dict(chunk)
                chunk_copy["score"] = score
                chunk_copy["semantic_score"] = float(semantic_scores[chunks.index(chunk)])
                chunk_copy["priority_score"] = chunk.get("priority", 0.5)
                chunk_copy["selection_reason"] = f"High relevance ({score:.3f}) from {source}"
                
                selected.append(chunk_copy)
                total_chars += len(chunk["text"])
                sources_used.add(source)
            
            # Step 5: Log selection details for debugging
            print(f"🔍 Context Selection Summary:")
            print(f"   📊 Total chunks available: {len(chunks)}")
            print(f"   🎯 Chunks selected: {len(selected)}")
            print(f"   📏 Total characters: {total_chars}/{max_chars}")
            print(f"   🏷️ Sources used: {', '.join(sources_used)}")
            
            if selected:
                print(f"   🏆 Top chunk score: {selected[0].get('score', 0):.3f}")
                print(f"   📝 Top chunk source: {selected[0].get('source', 'unknown')}")
            
            return selected
            
        except Exception as e:
            print(f"⚠️ Intelligent ranking failed ({str(e)}). Falling back to basic scoring.")
            
            # Fallback: Basic token overlap scoring
            def tokenize(text: str) -> List[str]:
                return re.findall(r"[a-zA-Z0-9']+", (text or "").lower())

            query_tokens = set(tokenize(query))
            ranked_with_scores: List[Dict[str, Any]] = []
            
            for chunk in chunks:
                text = chunk.get("text", "")
                tokens = set(tokenize(text))
                
                # Calculate overlap score
                overlap = len(query_tokens & tokens)
                length_penalty = max(1.0, len(text) / 300.0)  # Adjusted for new chunk size
                score = overlap / length_penalty
                
                # Apply priority boost
                priority_boost = chunk.get("priority", 0.5)
                final_score = score * (1 + priority_boost)
                
                c_copy = dict(chunk)
                c_copy["score"] = final_score
                c_copy["fallback_method"] = "token_overlap"
                ranked_with_scores.append(c_copy)

            # Sort and select
            ranked_with_scores.sort(key=lambda x: x.get("score", 0.0), reverse=True)
            selected: List[Dict[str, Any]] = []
            total_chars = 0
            
            for c in ranked_with_scores[:top_k]:
                if total_chars + len(c.get("text", "")) > max_chars:
                    continue
                selected.append(c)
                total_chars += len(c.get("text", ""))
            
            return selected

    def _monitor_context_quality(self, prompt: str, context: str, final_prompt: str) -> Dict[str, Any]:
        """Monitor context quality and provide insights to prevent context issues."""
        analysis = {
            "prompt_length": len(prompt),
            "context_length": len(context),
            "final_length": len(final_prompt),
            "context_ratio": len(context) / len(final_prompt) if final_prompt else 0,
            "context_efficiency": "Unknown",
            "potential_issues": [],
            "recommendations": []
        }
        
        # Analyze context efficiency
        if analysis["context_ratio"] > 0.7:
            analysis["context_efficiency"] = "Poor - Context dominates prompt"
            analysis["potential_issues"].append("Context too long, may cause lost-in-middle")
            analysis["recommendations"].append("Reduce context length or increase prompt length")
        elif analysis["context_ratio"] > 0.5:
            analysis["context_efficiency"] = "Fair - Context is substantial"
            analysis["potential_issues"].append("Context may interfere with task understanding")
            analysis["recommendations"].append("Consider reducing context or restructuring prompt")
        elif analysis["context_ratio"] > 0.3:
            analysis["context_efficiency"] = ("Good - Balanced context")
        else:
            analysis["context_efficiency"] = ("Excellent - Minimal context interference")
        
        # Check for potential lost-in-middle issues
        if len(final_prompt) > MAX_PROMPT_LENGTH:
            analysis["potential_issues"].append("Total prompt too long")
            analysis["recommendations"].append("Reduce context or simplify instructions")
        
        # Log analysis
        print(f"🔍 Context Quality Analysis:")
        print(f"   📏 Prompt: {analysis['prompt_length']} chars")
        print(f"   📏 Context: {analysis['context_length']} chars")
        print(f"   📏 Final: {analysis['final_length']} chars")
        print(f"   📊 Context Ratio: {analysis['context_ratio']:.1%}")
        print(f"   🎯 Efficiency: {analysis['context_efficiency']}")
        
        if analysis["potential_issues"]:
            print(f"   ⚠️ Issues: {', '.join(analysis['potential_issues'])}")
            print(f"   💡 Recommendations: {', '.join(analysis['recommendations'])}")
        
        return analysis

    def _inject_intelligent_context(self, user_prompt: str, available_context: Dict[str, Any]) -> str:
        """Intelligently inject context to prevent 'Lost-in-the-Middle' syndrome."""
        print(f"🧠 Intelligent Context Injection for prompt: {len(user_prompt)} chars")
        
        # Step 1: Prepare all available context sources
        all_chunks = []
        
        # Add Notion data chunks
        if available_context.get("notion"):
            notion_text = str(available_context["notion"])
            if len(notion_text) > 100:  # Only chunk if substantial
                notion_chunks = self._chunk_text(notion_text, "notion_data")
                all_chunks.extend(notion_chunks)
                print(f"   📋 Notion chunks: {len(notion_chunks)}")
        
        # Add PDF content chunks
        if available_context.get("pdf_content"):
            pdf_text = available_context["pdf_content"]
            if len(pdf_text) > 100:
                pdf_chunks = self._chunk_text(pdf_text, "pdf_content")
                all_chunks.extend(pdf_chunks)
                print(f"   📄 PDF chunks: {len(pdf_chunks)}")
        
        # Add writing style chunks
        if available_context.get("writing_style"):
            style_text = str(available_context["writing_style"])
            if len(style_text) > 100:
                style_chunks = self._chunk_text(style_text, "writing_style")
                all_chunks.extend(style_chunks)
                print(f"   ✍️ Writing style chunks: {len(style_chunks)}")
        
        # Add email template context
        if available_context.get("email_template_context"):
            template_text = available_context["email_template_context"]
            if len(template_text) > 100:
                template_chunks = self._chunk_text(template_text, "email_template")
                all_chunks.extend(template_chunks)
                print(f"   📧 Template chunks: {len(template_chunks)}")
        
        # Step 2: Rank and select most relevant chunks
        if all_chunks:
            print(f"   🔍 Ranking {len(all_chunks)} total chunks...")
            selected_chunks = self._rank_relevant_chunks(
                query=user_prompt,
                chunks=all_chunks,
                top_k=TOP_K_CONTEXT_CHUNKS,
                max_chars=MAX_CONTEXT_CHARS
            )
            
            if selected_chunks:
                # Step 3: Format context for injection
                context_sections = []
                for chunk in selected_chunks:
                    source = chunk["source"]
                    text = chunk["text"]
                    score = chunk.get("score", 0)
                    
                    # Format based on source type
                    if source == "notion_data":
                        context_sections.append(f"📋 NOTION CONTEXT (relevance: {score:.3f}):\n{text}")
                    elif source == "pdf_content":
                        context_sections.append(f"📄 PDF CONTENT (relevance: {score:.3f}):\n{text}")
                    elif source == "writing_style":
                        context_sections.append(f"✍️ WRITING STYLE (relevance: {score:.3f}):\n{text}")
                    elif source == "email_template":
                        context_sections.append(f"📧 TEMPLATE CONTEXT (relevance: {score:.3f}):\n{text}")
                    else:
                        context_sections.append(f"📚 {source.upper()} (relevance: {score:.3f}):\n{text}")
                
                # Step 4: Combine context sections
                combined_context = "\n\n".join(context_sections)
                
                # Step 5: Strategic placement based on CONTEXT_PLACEMENT setting
                if CONTEXT_PLACEMENT == "END":
                    # Place context at the end to avoid "lost in middle"
                    final_prompt = f"{user_prompt}\n\n🔍 RELEVANT CONTEXT:\n{combined_context}"
                    print(f"   📍 Context placed at END (prevents lost-in-middle)")
                else:
                    # Place context at beginning (less optimal but configurable)
                    final_prompt = f"🔍 RELEVANT CONTEXT:\n{combined_context}\n\n{user_prompt}"
                    print(f"   📍 Context placed at BEGINNING")
                
                print(f"   ✅ Context injection complete: {len(final_prompt)} total chars")
                print(f"   📊 Context efficiency: {len(combined_context)}/{len(final_prompt)} chars ({len(combined_context)/len(final_prompt)*100:.1f}%)")
                
                return final_prompt
            else:
                print(f"   ⚠️ No relevant chunks selected, using prompt without context")
                return user_prompt
        else:
            print(f"   ℹ️ No context available, using prompt without context")
            return user_prompt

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

# Initialize SaaS manager for import by other modules
saas_manager = ComposioSaaSManager()
