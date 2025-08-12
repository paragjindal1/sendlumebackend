import mongoose from "mongoose";

const emailSchema = new mongoose.Schema(
  {
    group: { type: String, trim: true },
    firstName: { type: String, required: true, trim: true },
    lastName: { type: String, required: true, trim: true },
    email: { type: String, required: true, lowercase: true, trim: true },
    phoneNumber: { type: String, trim: true },
    status: {
      type: String,
      enum: ["Subscribe", "Unsubscribe"],
      default: "Subscribe",
    },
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

userEmailListSchema.index(
  { userId: 1, "emails.email": 1 },
  { unique: true }
);

export const UserEmailList = mongoose.model("UserEmailList", userEmailListSchema);
