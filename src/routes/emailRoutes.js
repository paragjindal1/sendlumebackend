import express from "express";
import { addEmails, deleteEmails, getEmails } from "../controller/emailController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

router.post("/add", protectedRoutes, addEmails);
router.get("/all", protectedRoutes, getEmails);
router.delete("/delete", protectedRoutes, deleteEmails);

export default router;
