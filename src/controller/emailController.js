import mongoose from "mongoose";
import EmailList from "../models/emailListModel.js";

export const addEmails = async (req, res) => {
  const userId = req.user._id;
  const { emails } = req.body;

  if (!userId || !emails || !Array.isArray(emails)) {
    return res.status(400).json({ message: "Invalid data format." });
  }

  if (emails.length === 0) {
    return res.status(400).json({ message: "No contacts provided." });
  }

  try {
    const validContacts = emails.filter(contact => 
      contact.email && 
      contact.firstName && 
      contact.lastName
    );

    if (validContacts.length === 0) {
      return res.status(400).json({ message: "No valid contacts found." });
    }

    const processedContacts = validContacts.map((contact) => ({
      email: contact.email.toLowerCase().trim(),
      firstName: contact.firstName.trim(),
      lastName: contact.lastName.trim(),
      phone: contact.phone ? contact.phone.trim() : null,
    }));

    let emailList = await EmailList.findOne({ userId });

    if (emailList) {
      const existingEmails = new Set(emailList.emails.map(e => e.email.toLowerCase()));
      
      const newContacts = processedContacts.filter(contact => 
        !existingEmails.has(contact.email)
      );

      if (newContacts.length === 0) {
        return res.status(400).json({ 
          message: "All provided contacts already exist in your list.",
          data: {
            totalProvided: emails.length,
            totalNew: 0,
            totalExisting: processedContacts.length,
            totalInList: emailList.emails.length
          }
        });
      }

      emailList.emails.push(...newContacts);
      await emailList.save();

      return res.status(200).json({
        message: `Successfully added ${newContacts.length} new contacts to your existing list`,
        data: {
          id: emailList._id,
          totalProvided: emails.length,
          totalNew: newContacts.length,
          totalSkipped: processedContacts.length - newContacts.length,
          totalInList: emailList.emails.length
        }
      });

    } else {
      const newEmailList = new EmailList({
        emails: processedContacts,
        userId
      });

      await newEmailList.save();

      return res.status(201).json({
        message: `Successfully created new contact list with ${processedContacts.length} contacts`,
        data: {
          id: newEmailList._id,
          totalProvided: emails.length,
          totalNew: processedContacts.length,
          totalSkipped: emails.length - processedContacts.length,
          totalInList: processedContacts.length
        }
      });
    }

  } catch (error) {
    console.error("Error adding contacts:", error.message);

    if (error.code === 11000) {
      return res.status(409).json({ 
        message: "Some contacts already exist with the provided email addresses." 
      });
    }

    return res.status(500).json({ message: "Server Error while processing contacts" });
  }
};

export const getEmails = async (req, res) => {
  const userId = req.user._id;

  try {
    const userEmailLists = await EmailList.find({ userId });

    if (!userEmailLists || userEmailLists.length === 0) {
      return res
        .status(404)
        .json({ message: "No emails found for this user." });
    }

    // Flatten all emails from multiple documents
    const allEmails = userEmailLists.map((doc) => doc.emails).flat();

    res.status(200).json({ emails: allEmails });
  } catch (error) {
    console.error("Error fetching emails:", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};

export const deleteEmails = async (req, res) => {
  const userId = req.user._id;
  const { ids } = req.body;

  if (!Array.isArray(ids) || ids.length === 0) {
    return res.status(400).json({ message: "No email IDs provided." });
  }

  try {
    const objectIds = ids.map(id => new mongoose.Types.ObjectId(id));

    const emailList = await EmailList.findOne({ userId });

    if (!emailList) {
      return res.status(404).json({ message: "Email list not found for user." });
    }

    const originalCount = emailList.emails.length;

    emailList.emails = emailList.emails.filter(
      email => !objectIds.some(id => id.equals(email._id))
    );

    const deletedCount = originalCount - emailList.emails.length;

    if (deletedCount === 0) {
      return res.status(400).json({ message: "No matching emails found to delete." });
    }

    await emailList.save();

    res.status(200).json({
      message: `${deletedCount} contact(s) deleted successfully.`,
      deletedCount,
    });

  } catch (error) {
    console.error("Error deleting contacts:", error);
    res.status(500).json({ message: "Server error while deleting contacts." });
  }
};