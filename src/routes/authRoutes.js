import express from "express";
import { check, login, logout, resendOtp, signup, verifyOtp } from "../controller/authController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

router.post("/signup", signup);
router.post("/login", login);
router.post("/logout", logout);
router.get("/check", protectedRoutes, check);
router.post('/verifyOtp', protectedRoutes, verifyOtp)
router.post('/resendOtp', protectedRoutes, resendOtp)

export default router;
