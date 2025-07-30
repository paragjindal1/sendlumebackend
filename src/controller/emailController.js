import EmailList from "../models/emailListModel.js";

export const addEmails = async (req, res) => {
  const userId = req.user._id;
  const { emails } = req.body;

  if (!userId || !emails || !Array.isArray(emails)) {
    return res.status(400).json({ message: "Invalid data format." });
  }

  try {
    const processedEmails = emails.map((email) => ({
      ...email,
      userId,
    }));

    const newEmailList = new EmailList({ emails: processedEmails });
    await newEmailList.save();

    res
      .status(201)
      .json({ message: "Emails added successfully", data: newEmailList });
  } catch (error) {
    console.error("Error adding emails:", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};

export const getEmails = async (req, res) => {
  const userId = req.user._id;

  try {
    const userEmails = await EmailList.find({
      "emails.userId": userId,
    });

    if (!userEmails || userEmails.length === 0) {
      return res.status(404).json({ message: "No emails found for this user." });
    }

    const filteredEmails = userEmails
      .map(entry => entry.emails.filter(e => e.userId.toString() === userId.toString()))
      .flat();

    res.status(200).json({ emails: filteredEmails });
  } catch (error) {
    console.error("Error fetching emails:", error.message);
    res.status(500).json({ message: "Server Error" });
  }
};