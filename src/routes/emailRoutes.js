import express from "express";
import { addEmails, getEmails } from "../controller/emailController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

router.post("/", protectedRoutes, addEmails);
router.get("/", protectedRoutes, getEmails);

export default router;
