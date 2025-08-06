import nodemailer from "nodemailer";
import dotenv from "dotenv";

dotenv.config();

const transporter = nodemailer.createTransport({
  host: "smtp.gmail.com",
  port: 587,
  secure: false,
  auth: {
    user: process.env.NODE_EMAIL,
    pass: process.env.NODE_PASSWORD,
  },
});

export const SendOtpEmail = async (recipientEmail, otpCode) => {
  try {
    const emailHTML = `
      <div style="font-family: Arial, sans-serif; max-width: 600px; margin: auto; padding: 20px; background: #ffffff; color: #000; border-radius: 10px; box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1);">
        <h2>Hi there,</h2>
        <p>Please use the following verification code to confirm your account:</p>
        
        <div style="font-size: 28px; font-weight: bold; color: #2193b0; background: #f1f1f1; padding: 10px; border-radius: 5px; display: inline-block; margin: 10px 0;">
          ${otpCode}
        </div>

        <p><strong>This code is valid for the next 10 minutes.</strong></p>
        <p style="color: #555;">For your security, never share this code with anyone. If you didn't request this verification, please ignore this email.</p>

        <p>Thanks,<br>The SendLume Team</p>

        <hr style="margin: 30px 0;" />
        <footer style="font-size: 12px; color: #555;">
          <p>You are receiving this message because you signed up for an account at sendlume.com.</p>
          <p>To change your communication settings, you can <strong>update your preferences</strong>. If you no longer wish to hear from us, you can <strong>unsubscribe instantly</strong>.</p>
          <p>© 2025 SendLume | <a href="#">Privacy Policy</a> | <a href="#">Terms of Service</a></p>
          <p><strong>Our mailing address:</strong><br>SendLume, E-1/347 Shiv Ram Park, Nangloi, Delhi – 110041, India</p>
          <p>This email was sent to ${recipientEmail}.</p>
        </footer>
      </div>
    `;

    await transporter.sendMail({
      from: `"SendLume" <${process.env.NODE_EMAIL}>`,
      to: recipientEmail,
      subject: `${otpCode} is your SendLume code`,
      html: emailHTML,
    });
  } catch (error) {
    console.error("Error sending OTP email:", error);
  }
};

export const SendWelcomeEmail = async (recipientEmail, firstName) => {
  try {
    const emailHTML = `
      <div style="font-family: Arial, sans-serif; max-width: 600px; margin: auto; padding: 20px; background: #ffffff; color: #000; border-radius: 10px; box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1);">
        <h2>Hi ${firstName},</h2>
        <p>I wanted to extend a personal welcome to the <strong>SendLume</strong> community.</p>
        <p>I created this platform to be the email outreach tool I always wanted: simple, powerful, and free from expensive monthly subscriptions. It's designed to help you connect with your audience, without the usual complexity.</p>
        <p>You can get started on your first campaign right away.</p>
        <p><a href="https://sendlume.app/dashboard" style="color: #2193b0; font-weight: bold;">[Go to Your Dashboard]</a></p>

        <p>If you have any questions or feedback, just reply directly to this email—I read every one.</p>
        
        <p>Best,<br><strong>Suraj</strong><br>Founder, SendLume</p>

        <hr style="margin: 30px 0;" />
        <footer style="font-size: 12px; color: #555;">
          <p>You are receiving this message because you signed up for an account at sendlume.com.</p>
          <p>To change your communication settings, you can <strong>update your preferences</strong>. If you no longer wish to hear from us, you can <strong>unsubscribe instantly</strong>.</p>
          <p>© 2025 SendLume | <a href="#">Privacy Policy</a> | <a href="#">Terms of Service</a></p>
          <p><strong>Our mailing address:</strong><br>SendLume, E-1/347 Shiv Ram Park, Nangloi, Delhi – 110041, India</p>
          <p>This email was sent to ${recipientEmail}.</p>
        </footer>
      </div>
    `;

    await transporter.sendMail({
      from: `"SendLume" <${process.env.NODE_EMAIL}>`,
      to: recipientEmail,
      subject: `A warm welcome to SendLume`,
      html: emailHTML,
    });
  } catch (error) {
    console.error("Error sending welcome email:", error);
  }
};

export const SendWaitlistAcceptedEmail = async (recipientEmail, firstName) => {
  try {
    const emailHTML = `
      <div style="font-family: Arial, sans-serif; max-width: 600px; margin: auto; padding: 20px; background: #ffffff; color: #000; border-radius: 10px; box-shadow: 0 4px 10px rgba(0, 0, 0, 0.1);">
        <h2>Hi ${firstName},</h2>

        <p>🎉 <strong>Welcome to SendLumeAI - You're In!</strong></p>

        <p>Congratulations! You've been selected from our waitlist to join the <strong>SendLumeAI</strong> beta.</p>

        <p>Your account is now active and ready to use. Here's what you can do:</p>
        <ul>
          <li>✓ Create and manage email campaigns</li>
          <li>✓ Build and segment your contact lists</li>
          <li>✓ Access to premium features during beta</li>
        </ul>

        <p style="margin-top: 20px;">
          🚀 <a href="https://sendlumeai.com/signup" style="color: #2193b0; font-weight: bold;">Get Started Now</a>
        </p>

        <p>Create your account and start using SendLumeAI today!</p>

        <h4>What’s Next?</h4>
        <ul>
          <li>• Complete your profile setup</li>
          <li>• Import your first contact list</li>
          <li>• Create your first campaign using AI-personalized emails</li>
        </ul>

        <p>If you have any issues, just reply to this email — we're here to help!</p>

        <p>Thank you for being part of our journey!</p>
        <p>— The SendLumeAI Team</p>

        <hr style="margin: 30px 0;" />
        <footer style="font-size: 12px; color: #555;">
          <p>Follow us: <a href="#">Twitter</a> | <a href="#">LinkedIn</a></p>
          <p>© 2025 SendLumeAI. All rights reserved.</p>
          <p>This email was sent to ${recipientEmail}.</p>
        </footer>
      </div>
    `;

    await transporter.sendMail({
      from: `"SendLumeAI" <${process.env.NODE_EMAIL}>`,
      to: recipientEmail,
      subject: `🎉 Welcome to SendLumeAI - You're In!`,
      html: emailHTML,
    });
  } catch (error) {
    console.error("Error sending waitlist acceptance email:", error);
  }
};
