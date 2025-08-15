# Environment Setup for Sendlume Backend

## 🔐 API Keys Security

Your API keys are now stored securely in environment variables instead of being hardcoded in the source code.

## 📋 Setup Instructions

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Create .env File
Copy the `env_file.txt` to `.env`:
```bash
cp env_file.txt .env
```

### 3. Configure Your .env File
Edit the `.env` file with your actual API keys:

```env
# API Keys - Store these securely and never commit to version control
COMPOSIO_API_KEY=your_composio_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
GEMINI_API_KEY=your_gemini_api_key_here

# Node API Configuration
NODE_API_BASE=http://localhost:3001
NODE_API_KEY=your_node_api_key_here

# Flask Configuration
SECRET_KEY=your_secure_secret_key_here

# Other Configuration
SUPPORTED_APPS=notion
AUTH_CONFIG_IDS_NOTION=your_notion_auth_config_id_here
```

### 4. Security Best Practices

✅ **DO:**
- Keep your `.env` file private
- Use strong, unique secret keys
- Rotate API keys regularly
- Never commit `.env` to version control

❌ **DON'T:**
- Share your `.env` file
- Use default/example values in production
- Commit API keys to git
- Use the same keys across different environments

### 5. Environment Variables Reference

| Variable | Description | Required | Default |
|----------|-------------|----------|---------|
| `COMPOSIO_API_KEY` | Your Composio API key | Yes | - |
| `OPENAI_API_KEY` | Your OpenAI API key | Yes | - |
| `GEMINI_API_KEY` | Your Google Gemini API key | Yes | - |
| `NODE_API_BASE` | Node.js API base URL | No | `http://localhost:3001` |
| `NODE_API_KEY` | Node.js API authentication key | No | - |
| `SECRET_KEY` | Flask secret key | No | `your-secret-key-change-in-production` |
| `SUPPORTED_APPS` | Comma-separated list of supported apps | No | `notion` |
| `AUTH_CONFIG_IDS_NOTION` | Notion auth config ID | No | `ac_HNnMMq5ZoIad` |

### 6. Testing Your Setup

Run the application to verify your environment variables are loaded correctly:

```bash
python app.py
```

You should see no errors about missing environment variables.

### 7. Troubleshooting

**Error: "Missing required environment variables"**
- Check that your `.env` file exists
- Verify all required API keys are set
- Ensure no extra spaces around the `=` sign

**Error: "ModuleNotFoundError: No module named 'dotenv'"**
- Install python-dotenv: `pip install python-dotenv`
- Or install all dependencies: `pip install -r requirements.txt`

## 🔄 Migration from Hardcoded Keys

The following changes were made to `app.py`:

1. **API Keys**: Moved from hardcoded dictionary to environment variables
2. **Configuration**: Made configurable via environment variables
3. **Secret Key**: Flask secret key now configurable
4. **Dependencies**: Added `python-dotenv` for environment variable loading

## 📝 Example .env File

```env
# Copy this template and fill in your actual values
COMPOSIO_API_KEY=your_composio_key_here
OPENAI_API_KEY=your_openai_key_here
GEMINI_API_KEY=your_gemini_key_here
NODE_API_BASE=http://localhost:3001
NODE_API_KEY=
SECRET_KEY=your_secure_secret_key_here
SUPPORTED_APPS=notion
AUTH_CONFIG_IDS_NOTION=ac_HNnMMq5ZoIad
```
