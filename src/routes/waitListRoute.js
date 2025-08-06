import express from "express";
import {
  addWaitListEmail,
  giveAccess,
} from "../controller/waitListController.js";

const router = express.Router();

router.post("/add", addWaitListEmail);
router.post("/giveAccess", giveAccess);

export default router;
