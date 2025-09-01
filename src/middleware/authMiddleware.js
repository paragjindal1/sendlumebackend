import jwt from "jsonwebtoken";
import User from "../models/userModel.js";

export const protectedRoutes = async (req, res, next) => {
  try {
    // Service-to-service auth using API key (for Python -> Node calls)
    const authHeader = req.headers.authorization || "";
    const serviceKey = process.env.SERVICE_API_KEY;
    
    // Debug logging for service auth
    console.log(`[auth] Service auth attempt:`);
    console.log(`   Auth header: ${authHeader}`);
    console.log(`   Service key from env: ${serviceKey ? 'SET' : 'NOT SET'}`);
    console.log(`   Service key value: ${serviceKey}`);
    console.log(`   Headers:`, req.headers);
    
    if (authHeader.startsWith("Bearer ") && serviceKey && authHeader.split(" ")[1] === serviceKey) {
      console.log("[auth] Service key accepted");
      const userId = req.headers["x-user-id"];
      if (!userId) return res.status(400).json({ message: "x-user-id header required" });

      const user = await User.findById(userId).select('-password');
      if(!user) {
        console.warn(`[auth] User ${userId} not found. Proceeding with service-auth fallback.`);
        // Minimal user object for service-to-service flows that only need _id
        req.user = { _id: userId };
        return next();
      }

      req.user = user;
      return next();
    }

    const token = req.cookies.jwt;
    if (!token) return res.status(401).json({ message: "No token provided" });

    const decoded = jwt.verify(token, process.env.JWT_KEY);

    if (!decoded) return res.status(401).json({ message: "Invalid token" });

    const user = await User.findById(decoded.userId).select('-password')

    if(!user) return res.status(404).json({message:'User not found'})

    req.user = user
    next()
  } catch (error) {
    console.log("Error in protected middleware", error.message);
    res.status(500).json({
      message: "Error in protected middleware",
    });
  }
};
