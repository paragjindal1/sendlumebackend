import express from "express";
import { getUserProfile, updateUserProfile } from "../controller/userController.js";
import { protectedRoutes } from "../middleware/authMiddleware.js";

const router = express.Router();

router.get("/", protectedRoutes, getUserProfile);
router.post("/", protectedRoutes, updateUserProfile);

// Integration endpoints - Simple mock responses for now
router.get("/:userId/status/:appName", (req, res) => {
  try {
    const { userId, appName } = req.params;
    console.log(`📊 Getting ${appName} status for user ${userId}`);
    
    // Simple mock response - in production, check actual integrations
    res.json({
      success: true,
      connected: false, // Default to not connected
      app_name: appName,
      user_id: userId,
      status: "not_connected"
    });
  } catch (error) {
    console.error(`❌ Error getting ${req.params.appName} status:`, error);
    res.status(500).json({
      success: false,
      error: error.message
    }); 
  }
});

router.post("/:userId/connect/:appName", (req, res) => {
  try {
    const { userId, appName } = req.params;
    console.log(`🔗 Connecting user ${userId} to ${appName}`);
    
    if (appName !== 'notion') {
      return res.status(400).json({
        success: false,
        error: `App ${appName} not supported yet`
      });
    }
    
    // Mock connection response
    res.json({
      success: true,
      message: `Connected to ${appName}`,
      redirect_url: `https://www.notion.so/oauth/authorize?client_id=test&redirect_uri=test`,
      app_name: appName,
      user_id: userId
    });
  } catch (error) {
    console.error(`❌ Error connecting to ${req.params.appName}:`, error);
    res.status(500).json({
      success: false,
      error: error.message
    });
  }
});

router.post("/:userId/disconnect/:appName", (req, res) => {
  try {
    const { userId, appName } = req.params;
    console.log(`🔌 Disconnecting user ${userId} from ${appName}`);
    
    res.json({
      success: true,
      message: `Disconnected from ${appName}`,
      app_name: appName,
      user_id: userId
    });
  } catch (error) {
    console.error(`❌ Error disconnecting from ${req.params.appName}:`, error);
    res.status(500).json({
      success: false,
      error: error.message
    });
  }
});

router.get("/:userId/fetch-notion-data", (req, res) => {
  try {
    const { userId } = req.params;
    console.log(`📄 Fetching Notion data for user ${userId}`);
    
    // Mock Notion data response
    res.json({
      success: true,
      data: {
        pages: {
          data: {
            response_data: {
              results: [
                {
                  id: "page_1",
                  title: "Sample Notion Page",
                  content: "This is a sample Notion page content.",
                  created_at: new Date().toISOString()
                }
              ]
            }
          }
        }
      }
    });
  } catch (error) {
    console.error(`❌ Error fetching Notion data:`, error);
    res.status(500).json({
      success: false,
      error: error.message
    });
  }
});

export default router;
