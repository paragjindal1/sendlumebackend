import EmailList from "../models/emailListModel.js";

export const addEmails = async (req, res) => {
  const userId = req.user._id;
  const { emails } = req.body;

  if (!userId || !emails || !Array.isArray(emails)) {
    return res.status(400).json({ message: "Invalid data format." });
  }

  try {
    const newEmailList = new EmailList({
      userId,
      emails,
    });

    await newEmailList.save();

    res.status(201).json({
      message: "Emails added successfully",
      data: newEmailList,
    });
  } catch (error) {
    console.error("Error adding emails:", error.message);
    res.status(500).json({ message: "Server Error" });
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
    const allEmails = userEmailLists
      .map((doc) => doc.emails)
      .flat();

    res.status(200).json({ emails: allEmails });
  } catch (error) {
    console.error("Error fetching emails:", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};
