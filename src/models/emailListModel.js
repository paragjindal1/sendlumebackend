import mongoose from "mongoose";

const emailInfoSchema = new mongoose.Schema({
  firstName: { type: String, required: true },
  lastName: { type: String, required: true },
  email: { type: String, required: true },
  phoneNumber: { type: String },
  status: {
    type: String,
    enum: ["Subscribe", "Unsubscribe"],
    default: "Subscribe",
  },
}, { _id: true });

const emailListSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
    },
    name: { type: String, required: true },
    description: { type: String },
    emails: [emailInfoSchema],
  },
  { timestamps: true }
);

const campaignSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
    },
    listId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "EmailList",
      required: true,
    },
    subject: { type: String, required: true },
    content: { type: String, required: true },
    status: {
      type: String,
      enum: ["Draft", "Scheduled", "Sent"],
      default: "Draft",
    },
    scheduledAt: { type: Date },
  },
  { timestamps: true }
);

export const EmailList = mongoose.model("EmailList", emailListSchema);
export const Campaign = mongoose.model("Campaign", campaignSchema);
