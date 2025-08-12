import mongoose from "mongoose";

const writingStyleAnalysisSchema = new mongoose.Schema(
  {
    writing_tone: { type: String },
    vocabulary_style: { type: String },
    communication_approach: { type: String },
    personality_in_writing: { type: String },
    greeting_preferences: { type: String },
    closing_preferences: { type: String },
    confidence_level: { type: String },
    content_sources_analyzed: [{ type: String }],
  },
  { _id: false }
);

const analysisDataSchema = new mongoose.Schema(
  {
    personalization_level: { type: String },
    data_sources: [{ type: String }],
    context_quality: { type: String },
    writing_style_analysis: writingStyleAnalysisSchema,
  },
  { _id: false }
);

const analysisUserSchema = new mongoose.Schema({
  user_id: { type: String, required: true },
  cache_type: { type: String, required: true, enum: ["voice_fingerprint", "context_meta"] },
  data: {
    analysis: analysisDataSchema,
  },
  created_at: { type: Date, default: Date.now },
  expires_at: { type: Date, default: null },
});

analysisUserSchema.index({ expires_at: 1 }, { expireAfterSeconds: 0 });

export const AnalysisUser = mongoose.model("AnalysisUser", analysisUserSchema);
