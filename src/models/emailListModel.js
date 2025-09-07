import mongoose from "mongoose";
import crypto from "crypto"

const emailSchema = new mongoose.Schema(
  {
    group: { type: String, trim: true, default: "ungrouped" },
    firstName: { type: String, required: true, trim: true },
    lastName: { type: String, trim: true },
    email: { type: String, required: true, lowercase: true, trim: true },
    phoneNumber: { type: String, trim: true },
    status: {
      type: String,
      enum: ["Subscribe", "Unsubscribe"],
      default: "Subscribe",
    },

    unsubscribeToken: { type: String },
  },
  { _id: true }
);

const userEmailListSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
      unique: true,
    },
    emails: {
      type: [emailSchema],
      default: [],
    },
  },
  { timestamps: true }
);

userEmailListSchema.index({ userId: 1, "emails.email": 1 }, { unique: true });

userEmailListSchema.pre("save", function(next) {
  if (this.emails && this.emails.length) {
    this.emails.forEach(email => {
      if (!email.unsubscribeToken) {
        email.unsubscribeToken = crypto.randomBytes(16).toString("hex");
      }
    });
  }
  next();
});



export const UserEmailList = mongoose.model(
  "UserEmailList",
  userEmailListSchema
);
