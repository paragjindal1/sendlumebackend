import mongoose from "mongoose";

const emailInfoSchema = new mongoose.Schema({
  firstName: { type: String, required: true },
  lastName: { type: String, required: true },
  email: { type: String, required: true, unique: true },
  phoneNumber: { type: String },
  status: {
    type: String,
    enum: ["Subscribe", "Unsubscribe"],
    default: "Subscribe",
  },
});

const emailListSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
    },
    emails: [emailInfoSchema],
  },
  { timestamps: true }
);

export default mongoose.model("EmailList", emailListSchema);
