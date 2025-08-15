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
];

app.use(
  cors({
    origin: function (origin, callback) {
      if (!origin || allowedOrigins.includes(origin)) {
        callback(null, true);
      } else {
        callback(new Error("Not allowed by CORS"));
      }
    },
    credentials: true,
  })
);

app.get("/keepAlive", (req, res) => {
  res.status(200).json(null);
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
