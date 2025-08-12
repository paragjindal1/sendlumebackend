import { AnalysisUser } from "../models/analysisUserModel.js";

// 1. Analyze user profile (Partial update safe)
export const analyzeUserProfile = async (req, res) => {
  try {
    const user_id = req.user._id;
    const { notion_content, pdf_content } = req.body;

    // TODO: Replace with AI-powered analysis
    const analysis = {
      personalization_level: "High",
      data_sources: ["Notion", "PDF"],
      context_quality: "Very High",
      writing_style_analysis: {
        writing_tone: "Friendly, confident",
        vocabulary_style: "Simple, direct",
        communication_approach: "Concise with clear CTA",
        personality_in_writing: "Professional yet approachable",
        greeting_preferences: "Hi",
        closing_preferences: "Best regards",
        confidence_level: "High",
        content_sources_analyzed: ["Notion Pages", "PDF"]
      }
    };

    const existingCache = await AnalysisUser.findOne({ user_id, cache_type: "context_meta" });

    let updatedData = { analysis };
    if (existingCache?.data) {
      updatedData = { ...existingCache.data, ...updatedData }; // merge old and new
    }

    const cache = await AnalysisUser.findOneAndUpdate(
      { user_id, cache_type: "context_meta" },
      {
        user_id,
        cache_type: "context_meta",
        data: updatedData,
        created_at: new Date(),
        expires_at: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000) // 7 days
      },
      { new: true, upsert: true }
    );

    res.json({ message: "Profile analyzed & cached", cache });
  } catch (error) {
    console.error("Error analyzing profile:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 2. Get cached profile
export const getUserProfile = async (req, res) => {
  try {
    const user_id = req.user._id;
    const cache = await AnalysisUser.findOne({ user_id, cache_type: "context_meta" });

    if (!cache) return res.status(404).json({ message: "No cached profile found" });

    res.json(cache);
  } catch (error) {
    console.error("Error getting profile:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 3. Compose email
export const composeEmail = async (req, res) => {
  try {
    const user_id = req.user._id;
    const { prompt, recipient_email, subject, pdf_content, email_template_context, notion_content } = req.body;

    const cache = await AnalysisUser.findOne({ user_id, cache_type: "context_meta" });

    // TODO: Replace with AI-powered generation
    const generated_email = {
      subject: subject || `Personalized: ${prompt?.substring(0, 20)}`,
      body: `Hi there,\n\nThis is a personalized email based on your prompt: "${prompt}".\n\nThanks!`,
      html_body: `<p>Hi there,</p><p>This is a personalized email based on your prompt: "${prompt}".</p><p>Thanks!</p>`,
      metadata: {
        generated_at: new Date(),
        personalization_used: !!cache
      }
    };

    res.json({ generated_email });
  } catch (error) {
    console.error("Error composing email:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 4. Send single email
export const sendEmail = async (req, res) => {
  try {
    const { recipient_email, subject, body, html_body } = req.body;
    // TODO: Integrate Gmail API send logic
    res.json({ status: "Email sent", recipient: recipient_email });
  } catch (error) {
    console.error("Error sending email:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 5. Send batch emails
export const sendBatchEmails = async (req, res) => {
  try {
    const { csv_data, prompt, subject, batch_size } = req.body;
    // TODO: Parse CSV, loop send in batches    
    res.json({ status: "Batch email send started", batch_size });
  } catch (error) {
    console.error("Error in batch send:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 6. Get context analysis
export const getContextAnalysis = async (req, res) => {
  try {
    const user_id = req.user._id;
    const cache = await AnalysisUser.findOne({ user_id, cache_type: "context_meta" });

    if (!cache) return res.status(404).json({ message: "No context analysis found" });

    res.json(cache.data);
  } catch (error) {
    console.error("Error getting context analysis:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 7. Submit feedback
export const submitFeedback = async (req, res) => {
  try {
    const user_id = req.user._id;
    const { feedback_metrics } = req.body;
    // TODO: Store feedback in DB
    res.json({ message: "Feedback received", feedback_metrics });
  } catch (error) {
    console.error("Error submitting feedback:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 8. Clear cache
export const clearCache = async (req, res) => {
  try {
    const user_id = req.user._id;
    await AnalysisUser.deleteMany({ user_id });
    res.json({ message: "Cache cleared" });
  } catch (error) {
    console.error("Error clearing cache:", error);
    res.status(500).json({ message: "Server error" });
  }
};
