import mongoose from "mongoose";

const userschema = new mongoose.Schema(
  {
    // --- Basic Account Info ---
    username: {
      type: String,
      required: true,
      unique: true,
      trim: true,
    },
    email: {
      type: String,
      required: true,
      unique: true,
      lowercase: true,
      trim: true,
    },
    password: {
      type: String,
      required: true,
    },
    verificationCode: {
      type: String,
      default: null,
      expire: 60 * 10,
    },
    isVerified: {
      type: Boolean,
      default: false,
    },

    // --- Profile Info ---
    profile: {
      fullName: { type: String, trim: true },
      company: { type: String, trim: true },
      phone: { type: String, trim: true },
      avatarUrl: { type: String, default: null },
    },

    // --- Account Settings ---
    settings: {
      timeZone: { type: String, default: "UTC" },
      emailSendingLimit: { type: Number, default: 1000 },
      preferences: {
        newsletter: { type: Boolean, default: true },
        notifications: { type: Boolean, default: true },
      },
    },

    // --- Subscription & Billing ---
    subscription: {
      planType: { type: String, enum: ["free", "pro", "enterprise"], default: "free" },
      status: { type: String, enum: ["active", "inactive", "trial"], default: "trial" },
      renewalDate: { type: Date },
      billingDetails: {
        cardLast4: { type: String },
        cardBrand: { type: String },
        billingAddress: { type: String },
      },
    },
  },
  {
    timestamps: true,
  }
);

const User = mongoose.model("User", userschema);
export default User;
