import express from "express";
import {
  addWaitListEmail,
  getAllWaitListEmail,
  giveAccess,
} from "../controller/waitListController.js";

const router = express.Router();

router.post("/add", addWaitListEmail);
router.post("/giveAccess", giveAccess);
router.get("/getAll", getAllWaitListEmail);

export default router;
