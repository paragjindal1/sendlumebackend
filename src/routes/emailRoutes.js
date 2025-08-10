import express from "express";
import {
  deleteEmailList,
  getAllEmailLists,
  getEmailListById,
  sendCampaignToList,
  uploadEmailList,
} from "../controller/emailController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();
router.post("/upload", protectedRoutes, uploadEmailList); // Create or update a list
router.get("/", protectedRoutes, getAllEmailLists); // Get all lists
router.get("/:listId", protectedRoutes, getEmailListById); // Get one list
router.delete("/:listId", protectedRoutes, deleteEmailList); // Delete a list
router.post("/send-campaign", protectedRoutes, sendCampaignToList); // Send to list

export default router;
