import Campaign from "../models/campaignsModel.js";

// Create a new campaign
export const createCampaign = async (req, res) => {
  try {
    const { campaignName, description, contactLists, emailTemplates } = req.body;
    const owner = req.user._id;

    const campaign = new Campaign({
      campaignName,
      description,
      owner,
      contactLists,
      emailTemplates,
      status: "draft"
    });

    const savedCampaign = await campaign.save();
    res.status(201).json({
      success: true,
      message: "Campaign created successfully",
      campaign: savedCampaign
    });
  } catch (error) {
    console.error("Error creating campaign:", error);
    res.status(500).json({
      success: false,
      message: "Server error",
      error: error.message
    });
  }
};

// Get all campaigns for a user
export const getCampaigns = async (req, res) => {
  try {
    const owner = req.user._id;
    const campaigns = await Campaign.find({ owner }).sort({ createdAt: -1 });
    
    res.json({
      success: true,
      campaigns
    });
  } catch (error) {
    console.error("Error getting campaigns:", error);
    res.status(500).json({
      success: false,
      message: "Server error",
      error: error.message
    });
  }
};

// Get campaign by ID
export const getCampaignById = async (req, res) => {
  try {
    const { id } = req.params;
    const owner = req.user._id;
    
    const campaign = await Campaign.findOne({ _id: id, owner });
    
    if (!campaign) {
      return res.status(404).json({
        success: false,
        message: "Campaign not found"
      });
    }
    
    res.json({
      success: true,
      campaign
    });
  } catch (error) {
    console.error("Error getting campaign:", error);
    res.status(500).json({
      success: false,
      message: "Server error",
      error: error.message
    });
  }
};

// Update campaign
export const updateCampaign = async (req, res) => {
  try {
    const { id } = req.params;
    const owner = req.user._id;
    const updateData = req.body;
    
    const campaign = await Campaign.findOneAndUpdate(
      { _id: id, owner },
      updateData,
      { new: true, runValidators: true }
    );
    
    if (!campaign) {
      return res.status(404).json({
        success: false,
        message: "Campaign not found"
      });
    }
    
    res.json({
      success: true,
      message: "Campaign updated successfully",
      campaign
    });
  } catch (error) {
    console.error("Error updating campaign:", error);
    res.status(500).json({
      success: false,
      message: "Server error",
      error: error.message
    });
  }
};

// Delete campaign
export const deleteCampaign = async (req, res) => {
  try {
    const { id } = req.params;
    const owner = req.user._id;
    
    const campaign = await Campaign.findOneAndDelete({ _id: id, owner });
    
    if (!campaign) {
      return res.status(404).json({
        success: false,
        message: "Campaign not found"
      });
    }
    
    res.json({
      success: true,
      message: "Campaign deleted successfully"
    });
  } catch (error) {
    console.error("Error deleting campaign:", error);
    res.status(500).json({
      success: false,
      message: "Server error",
      error: error.message
    });
  }
};

// Save campaign as draft
export const saveCampaignDraft = async (req, res) => {
  try {
    const { name, senderEmail, receiverList, emailSubject, emailContent, prompt } = req.body;
    const owner = req.user._id;

    // Create email template from campaign data
    const emailTemplate = {
      subject: emailSubject || "Campaign Subject",
      body: emailContent || "Campaign Content"
    };

    const campaign = new Campaign({
      campaignName: name || "Untitled Campaign",
      description: prompt || "Campaign description",
      owner,
      emailTemplates: [emailTemplate],
      status: "draft"
    });

    const savedCampaign = await campaign.save();
    
    res.json({
      success: true,
      message: "Campaign draft saved successfully",
      campaign_id: savedCampaign._id
    });
  } catch (error) {
    console.error("Error saving campaign draft:", error);
    res.status(500).json({
      success: false,
      message: "Server error",
      error: error.message
    });
  }
};
