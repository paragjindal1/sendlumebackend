import express from "express";
import { addEmails, deleteEmails, getEmails,addEmailByCsv } from "../controller/emailController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

router.post("/", protectedRoutes, addEmails);
router.get("/", protectedRoutes, getEmails);
router.delete("/", protectedRoutes, deleteEmails);
router.post("/csv-upload",protectedRoutes,addEmailByCsv)

export default router;
