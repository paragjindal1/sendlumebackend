import mongoose from "mongoose";

const campaignSchema = new mongoose.Schema(
  {
    campaignName: {
      type: String,
      required: true,
      trim: true,
    },
    description: {
      type: String,
      trim: true,
    },
    owner: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User", // Reference to User model
      required: true,
    },
    contactLists: [
      {
        type: mongoose.Schema.Types.ObjectId,
        ref: "ContactList", // Reference to Contact Lists
      },
    ],
    emailTemplates: [
      {
        subject: {
          type: String,
          required: true,
        },
        body: {
          type: String,
          required: true,
        },
      },
    ],
    aiPersonalizationData: [
      {
        contactId: {
          type: mongoose.Schema.Types.ObjectId,
          ref: "Contact", // Reference to individual contacts
          required: true,
        },
        prospectResearch: {
          type: String, // AI-generated research data about the contact
        },
        generatedEmailContent: {
          type: String, // AI-generated personalized email
        },
      },
    ],
    status: {
      type: String,
      enum: ["draft", "scheduled", "sending", "completed"],
      default: "draft",
    },
  },
  { timestamps: true }
);

const Campaign = mongoose.model("Campaign", campaignSchema);
export default Campaign;
