import express from "express";
import {
  createCampaign,
  getCampaigns,
  getCampaignById,
  updateCampaign,
  deleteCampaign,
  saveCampaignDraft,
} from "../controller/campaignController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

// Campaign CRUD operations
router.post("/create", protectedRoutes, createCampaign);
router.get("/", protectedRoutes, getCampaigns);
router.get("/:id", protectedRoutes, getCampaignById);
router.put("/:id", protectedRoutes, updateCampaign);
router.delete("/:id", protectedRoutes, deleteCampaign);

// Campaign draft operations
router.post("/draft", protectedRoutes, saveCampaignDraft);

export default router;
