import { UserEmailList } from "../models/emailListModel.js";

export const addEmails = async (req, res) => {
  const userId = req.user._id;
  const { groupName, emails } = req.body;

  if (!emails || !Array.isArray(emails) || emails.length === 0) {
    return res.status(400).json({ message: "Emails array is required." });
  }

  try {
    const processedEmails = emails.map((e) => ({
      group: groupName?.trim() || undefined,
      firstName: e.firstName.trim(),
      lastName: e.lastName.trim(),
      email: e.email.toLowerCase().trim(),
      phoneNumber: e.phoneNumber ? String(e.phoneNumber).trim() : undefined,
      status: e.status || "Subscribe",
    }));

    let userList = await UserEmailList.findOne({ userId });

    if (!userList) {
      userList = new UserEmailList({ userId, emails: processedEmails });
    } else {
      const existingEmails = new Set(userList.emails.map(e => e.email));
      const newEmails = processedEmails.filter(e => !existingEmails.has(e.email));

      if (newEmails.length === 0) {
        return res.status(200).json({ message: "No new emails to add." });
      }

      userList.emails.push(...newEmails);
    }

    await userList.save();

    res.status(200).json({
      message: "Emails added successfully.",
      totalInList: userList.emails.length,
      emails: userList.emails
    });

  } catch (err) {
    console.error("Error adding emails:", err);
    res.status(500).json({ message: "Server error while adding emails." });
  }
};

export const getEmails = async (req, res) => {
  const userId = req.user._id;

  try {
    const userList = await UserEmailList.findOne({ userId });

    if (!userList) {
      return res.status(404).json({ message: "No emails found for this user." });
    }

    res.status(200).json(userList);
  } catch (err) {
    console.error("Error fetching emails:", err);
    res.status(500).json({ message: "Server error while fetching emails." });
  }
};

export const deleteEmails = async (req, res) => {
  const userId = req.user._id;
  const { ids } = req.body;

  if (!ids || !Array.isArray(ids) || ids.length === 0) {
    return res.status(400).json({ message: "IDs array is required for deletion." });
  }

  try {
    // Find the user's email list
    const userList = await UserEmailList.findOne({ userId });

    if (!userList) {
      return res.status(404).json({ message: "No email list found for this user." });
    }

    // Filter out the emails whose _id is in the ids array
    const beforeCount = userList.emails.length;
    userList.emails = userList.emails.filter(
      (e) => !ids.includes(e._id.toString())
    );

    await userList.save();

    const deletedCount = beforeCount - userList.emails.length;

    res.status(200).json({
      message: `${deletedCount} email(s) deleted successfully.`,
      totalInList: userList.emails.length,
      emails: userList.emails,
    });
  } catch (err) {
    console.error("Error deleting emails:", err);
    res.status(500).json({ message: "Server error while deleting emails." });
  }
};
