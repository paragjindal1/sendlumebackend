import express from "express";
import dotenv from "dotenv";
import { ConnectDB } from "./src/lib/db.js";
import cookieParser from "cookie-parser";
import authRoutes from "./src/routes/authRoutes.js";
import emailRoutes from "./src/routes/emailRoutes.js";
import waitListRoutes from "./src/routes/waitListRoutes.js";
import userRoutes from "./src/routes/userRoutes.js";
import analyzeRoutes from "./src/routes/analysisRoutes.js";
import campaignRoutes from "./src/routes/campaignRoutes.js";
import cors from "cors";

dotenv.config();
const app = express();

const PORT = process.env.PORT;

// Body parsing middleware
app.use(express.json({ limit: '10mb' }));
app.use(express.urlencoded({ extended: true, limit: '10mb' }));

// Debug middleware to log requests
app.use((req, res, next) => {
  console.log(`${req.method} ${req.path} - Body:`, req.body);
  next();
});
app.use(cookieParser());
const allowedOrigins = [
  "http://localhost:3000",
  "https://sendlume.com",
  "https://www.sendlume.com",
  "https://sendlume.vercel.app",
  "https://sendlume.netlify.app",
];

app.use(
  cors({
    origin: function (origin, callback) {
      // Allow requests with no origin (like mobile apps or curl requests)
      if (!origin) return callback(null, true);
      
      // Check if origin is in allowed list
      if (allowedOrigins.includes(origin)) {
        return callback(null, true);
      }
      
      // Log blocked origins for debugging
      console.log(`🚫 CORS blocked origin: ${origin}`);
      console.log(`✅ Allowed origins: ${allowedOrigins.join(', ')}`);
      
      return callback(new Error(`Not allowed by CORS: ${origin}`));
    },
    credentials: true,
    methods: ['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
    allowedHeaders: ['Content-Type', 'Authorization', 'x-user-id', 'x-api-key'],
    optionsSuccessStatus: 200
  })
);

app.get("/keepAlive", (req, res) => {
  res.status(200).json(null);
});
// Debug route to check environment variables
app.get("/debug/env", (req, res) => {
  res.json({
    SERVICE_API_KEY: process.env.SERVICE_API_KEY ? "SET" : "NOT SET",
    SERVICE_API_KEY_VALUE: process.env.SERVICE_API_KEY,
    NODE_API_KEY: process.env.NODE_API_KEY ? "SET" : "NOT SET",
    NODE_API_KEY_VALUE: process.env.NODE_API_KEY,
    PORT: process.env.PORT,
    MONGODB_URL: process.env.MONGODB_URL ? "SET" : "NOT SET"
  });
});

// CORS debug route
app.get("/debug/cors", (req, res) => {
  res.json({
    allowedOrigins: allowedOrigins,
    requestOrigin: req.headers.origin,
    userAgent: req.headers['user-agent'],
    corsEnabled: true
  });
});

app.use("/api/waitlist", waitListRoutes);
app.use("/api/auth", authRoutes);
app.use("/api/email", emailRoutes);
app.use("/api/user", userRoutes);
app.use("/api/analyze", analyzeRoutes);
app.use("/api/campaigns", campaignRoutes);

app.listen(PORT, () => {
  ConnectDB();
  console.log(`Server is running on port ${PORT}`);
});
