import { AnalysisUser } from "../models/analysisUserModel.js";
import { sendGenericEmail } from "../lib/email.js";
import { EmailSendLog } from "../models/emailSendLogModel.js";
import axios from "axios"; // retained but no longer used for email sending
import { parse } from "csv-parse/sync";
import { UserEmailList } from "../models/emailListModel.js";


// 1. Analyze user profile (Partial update safe)
export const analyzeUserProfile = async (req, res) => {
  try {
    const user_id = String(req.user._id);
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
        content_sources_analyzed: ["Notion Pages", "PDF"],
      },
    };

    const existingCache = await AnalysisUser.findOne({
      user_id,
      cache_type: "context_meta",
    });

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
        expires_at: new Date(Date.now() + 7 * 24 * 60 * 60 * 1000), // 7 days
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
    const user_id = String(req.user._id);
    const cache = await AnalysisUser.findOne({
      user_id,
      cache_type: "context_meta",
    });

    if (!cache)
      return res.status(404).json({ message: "No cached profile found" });

    res.json(cache);
  } catch (error) {
    console.error("Error getting profile:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 3. Compose email
export const composeEmail = async (req, res) => {
  try {
    const user_id = String(req.user._id);
    const {
      prompt,
      recipient_email,
      subject,
      pdf_content,
      email_template_context,
      notion_content,
    } = req.body;

    const cache = await AnalysisUser.findOne({
      user_id,
      cache_type: "context_meta",
    });

    // TODO: Replace with AI-powered generation
    const generated_email = {
      subject: subject || `Personalized: ${prompt?.substring(0, 20)}`,
      body: `Hi there,\n\nThis is a personalized email based on your prompt: "${prompt}".\n\nThanks!`,
      html_body: `<p>Hi there,</p><p>This is a personalized email based on your prompt: "${prompt}".</p><p>Thanks!</p>`,
      metadata: {
        generated_at: new Date(),
        personalization_used: !!cache,
      },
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
    const userId = req.user._id;
    const { recipient_email, subject, body, html_body } = req.body;

    if (!recipient_email)
      return res.status(400).json({ message: "recipient_email is required" });

    // Always send via Nodemailer
    const info = await sendGenericEmail({
      to: recipient_email,
      subject,
      text: body,
      html: html_body,
    });

    await EmailSendLog.create({
      userId,
      recipient: recipient_email,
      subject,
      body,
      html_body,
      provider: "nodemailer",
      providerMessageId: info?.messageId,
      status: "sent",
    });

    res.json({
      status: "Email sent",
      provider: "nodemailer",
      recipient: recipient_email,
      messageId: info.messageId,
    });
  } catch (error) {
    console.error("Error sending email:", error);
    try {
      const userId = req.user?._id;
      await EmailSendLog.create({
        userId,
        recipient: req.body?.recipient_email,
        subject: req.body?.subject,
        body: req.body?.body,
        html_body: req.body?.html_body,
        provider: "nodemailer",
        status: "failed",
        error: error?.message,
      });
    } catch (_) {}
    res.status(500).json({ message: "Server error" });
  }
};

// 5. Send batch emails
export const sendBatchEmails = async (req, res) => {
  try {
    const userId = req.user._id;
    const { groupName, prompt, subject = "testing", batch_size = 10} = req.body;
     
    const records = await UserEmailList.find({userId ,
      // emails:{
      //   group:groupName
      // }
    })

  

    const filteredRecord = records.flatMap((r1) =>{
      const filter = r1.emails.filter(
        (r) => r.group === groupName && r.status === "Subscribe"
      );

      return filter
    })
      

    console.log(filteredRecord)

     for (const record of filteredRecord) {

      console.log(record)
        
         console.log(`sending mail ${record.email}`);
         const sended = await sendGenericEmail({
           to: record.email,
           test: "this is testing",
           subject,
           html: ` <tr>
            <td style="background:#f9f9f9; padding:20px; text-align:center; font-size:13px; color:#666; border-top:1px solid #eaeaea;">
              <p>© 2025 SendLume. All rights reserved.</p>
              <p>
                If you no longer wish to receive these emails,  
                <a href=${"https://sendlume.com/dashboard/6892494a244072b0c7978017/contacts"} style="color:#22BC66; text-decoration:none;">unsubscribe here</a>.
              </p>
            </td>
          </tr>
        </table>`,
         });

         console.log("sended to ", sended);
       
      }

     console.log(records);
    return res.json({ status: "Batch email send started", batch_size,filteredRecord});
  } catch (error) {
    console.error("Error in batch send:", error);
    //res.status(500).json({ message: "Server error" });
  }
};

// 6. Get context analysis
export const getContextAnalysis = async (req, res) => {
  try {
    const user_id = String(req.user._id);
    console.log("🔍 getContextAnalysis for user_id:", user_id);
    let cache = await AnalysisUser.findOne({
      user_id,
      cache_type: "context_meta",
    }).sort({ created_at: -1 });
    if (!cache) {
      // Fallback: get the latest any-type cache for visibility
      cache = await AnalysisUser.findOne({ user_id }).sort({ created_at: -1 });
    }

    if (!cache)
      return res.status(404).json({ message: "No context analysis found" });

    console.log("📊 Found cache:", JSON.stringify(cache, null, 2));

    // Return the analysis data directly
    if (cache.data && cache.data.analysis) {
      res.json(cache.data.analysis);
    } else {
      res.json(cache);
    }
  } catch (error) {
    console.error("❌ Error getting context analysis:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 7. Submit feedback
export const submitFeedback = async (req, res) => {
  try {
    const user_id = String(req.user._id);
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
    const user_id = String(req.user._id);
    await AnalysisUser.deleteMany({ user_id });
    res.json({ message: "Cache cleared" });
  } catch (error) {
    console.error("Error clearing cache:", error);
    res.status(500).json({ message: "Server error" });
  }
};

// 9. Save external AI analysis (from Python pipeline)
export const saveExternalAnalysis = async (req, res) => {
  try {
    const user_id = String(req.user._id);
    const { analysis, cache_type = "context_meta", ttlDays = 7 } = req.body;

    console.log("🔍 saveExternalAnalysis called with:");
    console.log("  user_id:", user_id);
    console.log("  analysis:", JSON.stringify(analysis, null, 2));
    console.log("  cache_type:", cache_type);

    if (!analysis)
      return res.status(400).json({ message: "analysis object is required" });

    const expiresAt = ttlDays
      ? new Date(Date.now() + ttlDays * 24 * 60 * 60 * 1000)
      : null;

    console.log("📝 Attempting to save to MongoDB...");

    const cache = await AnalysisUser.findOneAndUpdate(
      { user_id, cache_type },
      {
        $set: {
          user_id,
          cache_type,
          data: { analysis },
          created_at: new Date(),
          expires_at: expiresAt,
        },
      },
      {
        new: true,
        upsert: true,
        setDefaultsOnInsert: true,
        runValidators: true,
      }
    );

    if (!cache) {
      console.error(
        "❌ Upsert returned null. This indicates a filter mismatch or write failure."
      );
    } else {
      console.log("✅ MongoDB save successful:", cache?._id || cache);
      console.log(
        "📊 Document saved with user_id:",
        user_id,
        "cache_type:",
        cache_type
      );
    }

    res.json({ message: "Analysis saved", cache });
  } catch (error) {
    console.error("❌ Error saving analysis:", error);
    console.error("❌ Error details:", error.message);
    res.status(500).json({ message: "Server error" });
  }
};
