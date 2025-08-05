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
