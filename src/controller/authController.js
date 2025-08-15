import { SendOtpEmail, SendWelcomeEmail } from "../lib/email.js";
import { generateOtp, generateToken } from "../lib/utils.js";
import User from "../models/userModel.js";
import bcrypt from "bcrypt";
import { Waitlist } from "../models/waitList.js";

// SIGNUP
export const signup = async (req, res) => {
  const { username, email, password, profile, settings, subscription } = req.body;

  try {
    if (password.length < 6) {
      return res
        .status(400)
        .json({ message: "Password must be at least 6 characters" });
    }

    // Check waitlist access
    const waitListed = await Waitlist.findOne({ email });
    if (!waitListed || waitListed.access !== true) {
      return res.status(403).json({
        message: "You must be on the waitlist with access granted to sign up."
      });
    }

    // Prevent duplicate email
    const existingUser = await User.findOne({ email });
    if (existingUser) {
      return res
        .status(400)
        .json({ message: "User has already been registered." });
    }

    // Hash password
    const salt = await bcrypt.genSalt(10);
    const hashedPassword = await bcrypt.hash(password, salt);

    const verificationCode = generateOtp();

    // Create new user with optional profile/settings/subscription
    const newUser = new User({
      username,
      email,
      password: hashedPassword,
      verificationCode,
      profile: {
        fullName: profile?.fullName || "",
        company: profile?.company || "",
        phone: profile?.phone || "",
        avatarUrl: profile?.avatarUrl || null
      },
      settings: {
        timeZone: settings?.timeZone || "UTC",
        emailSendingLimit: settings?.emailSendingLimit || 1000,
        preferences: {
          newsletter: settings?.preferences?.newsletter ?? true,
          notifications: settings?.preferences?.notifications ?? true
        }
      },
      subscription: {
        planType: subscription?.planType || "free",
        status: subscription?.status || "trial",
        renewalDate: subscription?.renewalDate || null,
        billingDetails: subscription?.billingDetails || {}
      }
    });

    await newUser.save();

    // Send verification email
    await SendOtpEmail(email, verificationCode);

    // Generate token
    generateToken(newUser._id, res);

    res.status(200).json({
      _id: newUser._id,
      username: newUser.username,
      email: newUser.email,
      isVerified: newUser.isVerified,
      profile: newUser.profile,
      settings: newUser.settings,
      subscription: newUser.subscription
    });
  } catch (error) {
    console.error("Error Signup Controller", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};

// LOGIN
export const login = async (req, res) => {
  try {
    console.log('Login attempt - req.body:', req.body);
    console.log('Login attempt - Content-Type:', req.headers['content-type']);
    
    if (!req.body || typeof req.body !== 'object') {
      return res.status(400).json({ message: "Request body is required" });
    }
    
    const { email, password } = req.body;
    
    if (!email || !password) {
      return res.status(400).json({ message: "Email and password are required" });
    }
    const user = await User.findOne({ email });

    if (!user) return res.status(400).json({ message: "Invalid credentials" });

    const isPasswordCorrect = await bcrypt.compare(password, user.password);
    if (!isPasswordCorrect)
      return res.status(400).json({ message: "Invalid credentials" });

    generateToken(user._id, res);

    res.status(200).json({
      _id: user._id,
      username: user.username,
      email: user.email,
      profile: user.profile,
      settings: user.settings,
      subscription: user.subscription
    });
  } catch (error) {
    console.log("Error in Login Controller", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};

// LOGOUT
export const logout = (req, res) => {
  try {
    res.cookie("jwt", "", { maxAge: 0 });
    res.status(200).json({ message: "Logged Out" });
  } catch (error) {
    console.log("Error in Logout Controller", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};

// CHECK SESSION
export const check = (req, res) => {
  try {
    res.status(200).json(req.user);
  } catch (error) {
    console.log("Error in check controller", error.message);
    res.status(500).json({ message: "Internal server error" });
  }
};

// VERIFY OTP
export const verifyOtp = async (req, res) => {
  try {
    const userId = req.user?._id;
    const { otp } = req.body;

    if (!userId || !otp) {
      return res.status(400).json({ message: "OTP is required" });
    }

    const user = await User.findById(userId).select("-password -__v");
    if (!user) return res.status(404).json({ message: "User not found" });

    if (user.isVerified) {
      return res.status(400).json({ message: "User is already verified" });
    }

    if (user.verificationCode !== otp) {
      return res.status(400).json({ message: "Invalid OTP" });
    }

    const updatedUser = await User.findByIdAndUpdate(
      userId,
      { $set: { isVerified: true }, $unset: { verificationCode: 1 } },
      { new: true, select: "-password -__v" }
    );

    await SendWelcomeEmail(updatedUser.email, updatedUser.username);

    res.status(200).json({
      success: true,
      message: "OTP verified successfully",
      user: updatedUser
    });
  } catch (error) {
    console.error("Error verifying OTP:", error.message);
    res.status(500).json({ message: "Server error" });
  }
};

// RESEND OTP
export const resendOtp = async (req, res) => {
  try {
    const userId = req.user?._id;
    if (!userId) {
      return res.status(400).json({ message: "User ID missing from token" });
    }

    const user = await User.findById(userId);
    if (!user) return res.status(404).json({ message: "User not found" });

    if (user.isVerified) {
      return res.status(400).json({ message: "User is already verified" });
    }

    const newOtp = generateOtp();
    user.verificationCode = newOtp;
    await user.save();

    await SendOtpEmail(user.email, newOtp);

    res.status(200).json({ message: "OTP resent successfully" });
  } catch (error) {
    console.error("Error resending OTP:", error.message);
    res.status(500).json({ message: "Server error" });
  }
};
