import { createServerFn } from "@tanstack/react-start";
import { getAcademicSourceById, retrieveAcademicChunks, type AcademicSource } from "./corpus";
import { expandAcademicQueries } from "./search.server";
import { answerFromAcademicCandidates } from "./ranking.server";

export type AcademicChatAnswer = {
  answer: string;
  sources: AcademicSource[];
};

type ConversationMessage = { role: "user" | "assistant"; content: string };

export const askAcademicChat = createServerFn({ method: "POST" })
  .validator((data: { question: string; history?: ConversationMessage[] }) => {
    if (typeof data.question !== "string" || !data.question.trim()) throw new Error("Please enter a question.");
    if (data.question.length > 1200) throw new Error("Please keep your question under 1,200 characters.");
    const history: ConversationMessage[] = [];
    if (Array.isArray(data.history)) {
      for (const message of data.history.slice(-8)) {
        if (!message || typeof message !== "object") continue;
        if ((message.role === "user" || message.role === "assistant") && typeof message.content === "string") {
          history.push({ role: message.role, content: message.content.slice(0, 1600) });
        }
      }
    }
    return { question: data.question.trim(), history };
  })
  .handler(async ({ data }): Promise<AcademicChatAnswer> => {
    const apiKey = process.env["APINEX_API_KEY"];
    if (!apiKey) throw new Error("Chatbot setup is incomplete. Add APINEX_API_KEY to your server environment and restart the app.");

    const searchQueries = await expandAcademicQueries(apiKey, data.question, data.history);
    const chunks = retrieveAcademicChunks(searchQueries, 12);
    if (!chunks.length) {
      return { answer: "I couldn’t find relevant information for that question in the supplied academic files. Try asking about a course, semester, study level, credit hours, or one of the three programs.", sources: [] };
    }

    return answerFromAcademicCandidates(apiKey, data.question, data.history, chunks);
  });

export const getAcademicSourceDetails = createServerFn({ method: "GET" })
  .validator((data: { id: string }) => ({ id: data.id }))
  .handler(({ data }) => getAcademicSourceById(data.id) ?? null);
