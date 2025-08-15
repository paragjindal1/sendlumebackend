import mongoose from "mongoose";
import dotenv from "dotenv";

dotenv.config();

export const ConnectDB = async () => {
    try {
        const uri = process.env.MONGODB_URL || process.env.MONGODB_URI;
        if (!uri || typeof uri !== "string" || uri.trim().length === 0) {
            throw new Error("MONGODB_URL (or MONGODB_URI) is not set");
        }

        await mongoose.connect(uri)
        const { host, name } = mongoose.connection;
        console.log(`MongoDB connected successfully -> host: ${host}, db: ${name}`);
    } catch (error) {
        console.log("Error in connecting db: " + error)
        process.exit(1);
    }
}