import express from "express";
import {
  analyzeUserProfile,
  getUserProfile,
  composeEmail,
  sendEmail,
  sendBatchEmails,
  getContextAnalysis,
  submitFeedback,
  clearCache,
  saveExternalAnalysis,
} from "../controller/analysisController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

// Removed :user_id from all routes
router.post("/analyze-profile", protectedRoutes, analyzeUserProfile);
router.get("/profile", protectedRoutes, getUserProfile);
router.post("/compose-email", protectedRoutes, composeEmail);
router.post("/send-email", protectedRoutes, sendEmail);
router.post("/send-batch-emails", protectedRoutes, sendBatchEmails);
router.get("/context-analysis", protectedRoutes, getContextAnalysis);
router.post("/feedback", protectedRoutes, submitFeedback);
router.post("/cache-clear", protectedRoutes, clearCache);
router.post("/save-analysis", protectedRoutes, saveExternalAnalysis);

export default router;
