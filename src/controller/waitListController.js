import { SendWaitlistAcceptedEmail } from "../lib/email.js";
import { Waitlist } from "../models/waitList.js";

export const addWaitListEmail = async (req, res) => {
  const { email, fullName, whyAccess, problem } = req.body;
  try {
    if (!fullName || !email) {
      return res
        .status(400)
        .json({ message: "Full Name and Email are required." });
    }
    const waitlistEntry = await Waitlist.create({
      fullName,
      email,
      whyAccess,
      problem,
      access: false,
    });

    res.status(201).json({ success: true, data: waitlistEntry });
  } catch (error) {
    if (error.code === 11000) {
      return res
        .status(400)
        .json({ message: "This email is already on the waitlist." });
    }
    console.error("Error adding to waitlist:", error);
    res.status(500).json({ message: "Server error" });
  }
};

export const giveAccess = async (req, res) => {
  try {
    const { id } = req.body;

    if (!id) {
      return res.status(400).json({ message: "User ID is required." });
    }

    const user = await Waitlist.findById(id);

    if (!user) {
      return res.status(404).json({ message: "User not found." });
    }

    user.access = true;
    await user.save();

    await SendWaitlistAcceptedEmail(user.email, user.fullName);

    return res
      .status(200)
      .json({ message: "Access granted and email sent.", email: user.email });
  } catch (err) {
    console.error("Error in giveAccess:", err.message);
    return res.status(500).json({ message: "Server error." });
  }
};

export const getAllWaitListEmail = async (req, res) => {
  try {
    const emails = await Waitlist.find(); // Get all entries
    res.status(200).json({ success: true, emails });
  } catch (error) {
    res.status(500).json({ success: false, message: "Server Error" });
  }
};
