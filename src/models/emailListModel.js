import mongoose from "mongoose";

const emailInfoSchema = new mongoose.Schema({
  userId: {
    type: mongoose.Schema.Types.ObjectId,
    ref: "User",
    required: true,
  },
  firstName: { type: String, required: true },
  lastName: { type: String, required: true },
  email: { type: String, required: true, unique: true },
  phoneNumber: { type: String },
  status: {
    type: String,
    enum: ["subscribed", "unsubscribed"],
    default: "subscribed",
  },
});

const emailListSchema = new mongoose.Schema(
  {
    emails: [emailInfoSchema],
  },
  { timestamps: true }
);

export default mongoose.model("EmailList", emailListSchema);
