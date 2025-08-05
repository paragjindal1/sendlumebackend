import mongoose from "mongoose";

const waitlistSchema = new mongoose.Schema(
  {
    fullName: {
      type: String,
      required: true,
    },
    email: {
      type: String,
      required: true,
      unique: true,
    },
    whyAccess: {
      type: String,
      default: "",
    },
    problem: {
      type: String,
      default: "",
    },
    access: {
      type: Boolean,
      default: false,
    },
  },
  { timestamps: true }
);

export const Waitlist = mongoose.models.Waitlist || mongoose.model("Waitlist", waitlistSchema);
