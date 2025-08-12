import User from "../models/userModel.js";

// @desc Get logged-in user's profile
// @route GET /api/users/me
// @access Private
export const getUserProfile = async (req, res) => {
  try {
    const userId = req.user._id; // coming from auth middleware

    const user = await User.findById(userId).select("-password -verificationCode -__v");

    if (!user) {
      return res.status(404).json({ message: "User not found" });
    }

    res.status(200).json(user);
  } catch (error) {
    console.error("Error fetching user profile:", error.message);
    res.status(500).json({ message: "Server error" });
  }
};

// @desc Update logged-in user's profile/settings/subscription
// @route PUT /api/users/me
// @access Private
export const updateUserProfile = async (req, res) => {
  try {
    const userId = req.user._id;

    const updates = {};

    // Profile updates
    if (req.body.profile) updates.profile = req.body.profile;

    // Settings updates
    if (req.body.settings) updates.settings = req.body.settings;

    // Subscription updates
    if (req.body.subscription) updates.subscription = req.body.subscription;

    const updatedUser = await User.findByIdAndUpdate(
      userId,
      { $set: updates },
      { new: true, runValidators: true, select: "-password -verificationCode -__v" }
    );

    if (!updatedUser) {
      return res.status(404).json({ message: "User not found" });
    }

    res.status(200).json({
      message: "User updated successfully",
      user: updatedUser
    });
  } catch (error) {
    console.error("Error updating user profile:", error.message);
    res.status(500).json({ message: "Server error" });
  }
};
