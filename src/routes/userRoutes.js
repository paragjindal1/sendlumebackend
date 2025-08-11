import express from "express";
import { getUserProfile, updateUserProfile } from "../controller/userController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

router.get("/", protectedRoutes, getUserProfile);
router.post("/", protectedRoutes, updateUserProfile);

export default router;
