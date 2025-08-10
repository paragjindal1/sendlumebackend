import { EmailList, Campaign } from "../models/emailListModel.js";

export const uploadEmailList = async (req, res) => {
  const userId = req.user._id;
  const { listName, description, emails } = req.body;

  if (!listName || !emails || !Array.isArray(emails)) {
    return res.status(400).json({ message: "List name and emails are required." });
  }

  if (emails.length === 0) {
    return res.status(400).json({ message: "No contacts provided." });
  }

  try {
    const validContacts = emails.filter(
      (c) => c.email && c.firstName && c.lastName
    );

    if (validContacts.length === 0) {
      return res.status(400).json({ message: "No valid contacts found." });
    }

    const processedContacts = validContacts.map((contact) => ({
      email: contact.email.toLowerCase().trim(),
      firstName: contact.firstName.trim(),
      lastName: contact.lastName.trim(),
      phoneNumber: contact.phoneNumber?.trim() || null,
    }));

    let emailList = await EmailList.findOne({ userId, name: listName });

    let newContacts = [];

    if (emailList) {
      const existingEmails = new Set(
        emailList.emails.map((e) => e.email.toLowerCase())
      );

      newContacts = processedContacts.filter(
        (contact) => !existingEmails.has(contact.email)
      );

      if (newContacts.length > 0) {
        emailList.emails.push(...newContacts);
        if (description) emailList.description = description;
        await emailList.save();
      }
    } else {
      emailList = new EmailList({
        userId,
        name: listName,
        description,
        emails: processedContacts,
      });
      await emailList.save();
      newContacts = processedContacts;
    }

    res.status(200).json({
      message: "Email list saved successfully.",
      data: {
        listId: emailList._id,
        listName: emailList.name,
        totalProvided: emails.length,
        totalNew: newContacts.length,
        totalInList: emailList.emails.length,
      },
    });
  } catch (error) {
    console.error("Error uploading email list:", error);
    res.status(500).json({ message: "Server error while saving email list." });
  }
};

export const getAllEmailLists = async (req, res) => {
  const userId = req.user._id;

  try {
    const lists = await EmailList.find({ userId }).select("name description emails createdAt updatedAt");
    res.status(200).json(lists);
  } catch (error) {
    console.error("Error fetching email lists:", error);
    res.status(500).json({ message: "Server error while fetching lists." });
  }
};

export const getEmailListById = async (req, res) => {
  const userId = req.user._id;
  const { listId } = req.params;

  try {
    const list = await EmailList.findOne({ _id: listId, userId });

    if (!list) {
      return res.status(404).json({ message: "List not found." });
    }

    res.status(200).json(list);
  } catch (error) {
    console.error("Error fetching email list:", error);
    res.status(500).json({ message: "Server error while fetching list." });
  }
};

export const deleteEmailList = async (req, res) => {
  const userId = req.user._id;
  const { listId } = req.params;

  try {
    const deleted = await EmailList.findOneAndDelete({ _id: listId, userId });

    if (!deleted) {
      return res.status(404).json({ message: "List not found or already deleted." });
    }

    res.status(200).json({ message: "Email list deleted successfully." });
  } catch (error) {
    console.error("Error deleting email list:", error);
    res.status(500).json({ message: "Server error while deleting list." });
  }
};

export const sendCampaignToList = async (req, res) => {
  const userId = req.user._id;
  const { listId, subject, content, scheduledAt } = req.body;

  if (!listId || !subject || !content) {
    return res.status(400).json({ message: "List ID, subject, and content are required." });
  }

  try {
    const list = await EmailList.findOne({ _id: listId, userId });

    if (!list) {
      return res.status(404).json({ message: "Email list not found." });
    }

    const campaign = new Campaign({
      userId,
      listId,
      subject,
      content,
      scheduledAt,
      status: scheduledAt ? "Scheduled" : "Draft",
    });

    await campaign.save();

    res.status(200).json({ message: "Campaign saved successfully.", campaignId: campaign._id });

    if (!scheduledAt) {
      console.log(`Sending email to ${list.emails.length} contacts from list: ${list.name}`);
      // TODO: integrate with email provider like SendGrid/Mailgun
    }
  } catch (error) {
    console.error("Error sending campaign:", error);
    res.status(500).json({ message: "Server error while sending campaign." });
  }
};
