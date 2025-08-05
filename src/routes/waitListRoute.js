import express from "express";
import { addWaitListEmail } from "../controller/waitListController.js";

const router = express.Router();

router.post("/add", addWaitListEmail);

export default router;