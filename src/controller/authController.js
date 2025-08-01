import { SendOtpEmail, SendWelcomeEmail } from "../lib/email.js";
import { generateOtp, generateToken } from "../lib/utils.js";
import User from "../models/userModel.js";
import bcrypt from "bcrypt";
import { ConnectDB } from "../lib/db.js";

export const signup = async (req, res) => {
  const { username, email, password } = req.body;
  
  try {
    // Validate required fields
    if (!username || !email || !password) {
      return res.status(400).json({ 
        message: "Username, email, and password are required" 
      });
    }

    if (password.length < 6) {
      return res
        .status(400)
        .json({ message: "Password must be at least 6 characters" });
    }

    // Ensure database connection
    await ConnectDB();

    const user = await User.findOne({ email });

    if (user) {
      return res
        .status(400)
        .json({ message: "User has been already registered." });
    }

    const salt = await bcrypt.genSalt(10);
    const hashedPassword = await bcrypt.hash(password, salt);
    const verificationCode = generateOtp()

    const newUser = new User({
      username,
      email,
      password: hashedPassword,
      verificationCode,
    });
    
    await newUser.save();
    
    // Try to send email, but don't fail if email fails
    try {
      await SendOtpEmail(email, verificationCode);
    } catch (emailError) {
      console.error("Email sending failed:", emailError.message);
      // Continue with signup even if email fails
    }
    
    generateToken(newUser._id, res);
    
    res.status(200).json({
      _id: newUser._id,
      username: newUser.username,
      email: newUser.email,
      isVerified: newUser.isVerified,
    });
  } catch (error) {
    console.error("Error Signup Controller:", error.message);
    res.status(500).json({ 
      message: "Server Error",
      error: process.env.NODE_ENV === 'development' ? error.message : 'Internal server error'
    });
  }
};

export const login = async (req, res) => {
  const { email, password } = req.body;
  try {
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
    });
  } catch (error) {
    console.log("Error in Login Controller", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};

export const logout = (req, res) => {
  try {
    res.cookie("jwt", "", { maxAge: 0 });
    res.status(200).json({ message: "Logged Out" });
  } catch (error) {
    console.log("Error in Logout Controller", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};

export const check = (req, res) => {
  try {
    res.status(200).json(req.user);
  } catch (error) {
    console.log("Error in check controller", error.message);
    res.status(500).json({ message: "Internal server error" });
  }
};

export const verifyOtp = async (req, res) => {
  try {
    const userId = req.user?._id;
    const { otp } = req.body;

    if (!userId || !otp) {
      return res.status(400).json({ message: "OTP is required" });
    }

    const user = await User.findById(userId).select("-password -__v");

    if (!user) {
      return res.status(404).json({ message: "User not found" });
    }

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
      user: updatedUser,
    });
  } catch (error) {
    console.error("Error verifying OTP:", error.message);
    res.status(500).json({ message: "Server error" });
  }
};

export const resendOtp = async (req, res) => {
  try {
    const userId = req.user?._id;

    if (!userId) {
      return res.status(400).json({ message: "User ID missing from token" });
    }

    const user = await User.findById(userId);

    if (!user) {
      return res.status(404).json({ message: "User not found" });
    }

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