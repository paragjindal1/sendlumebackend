import mongoose from "mongoose";

const emailSendLogSchema = new mongoose.Schema(
  {
    userId: { type: mongoose.Schema.Types.ObjectId, ref: "User", required: true },
    recipient: { type: String, required: true },
    subject: { type: String },
    body: { type: String },
    html_body: { type: String },
    provider: { type: String, enum: ["nodemailer", "composio"], default: "nodemailer" },
    providerMessageId: { type: String },
    status: { type: String, enum: ["queued", "sent", "failed"], default: "sent" },
    error: { type: String },
    meta: { type: Object },
  },
  { timestamps: true }
);

export const EmailSendLog = mongoose.model("EmailSendLog", emailSendLogSchema);


