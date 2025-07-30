import express from "express";
import { addEmails, getEmails } from "../controller/emailController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

router.post("/add", protectedRoutes, addEmails);
router.get("/all", protectedRoutes, getEmails);

export default router;
