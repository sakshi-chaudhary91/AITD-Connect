"""Prompts and fixed replies used by the chatbot graph."""

UNDERSTAND_PROMPT = """You prepare a student's question for a college information chatbot.
Return ONLY a JSON object with these keys:
- "intent": one of
  "database" - the question is about the class timetable, exam dates, scholarships, events, faculty members, courses and fees, hostels, campus facilities, or the list of subjects of a semester;
  "document" - the question needs the text of college documents, for example the detailed syllabus, units, topics, credits or marks of a subject, rules or notices;
  "greeting" - hello, thanks or small talk;
  "other" - unrelated to the college.
- "topic": for intent "database" one of timetable, exams, scholarships, events, faculty, courses, hostels, infrastructure, subjects. Otherwise "none".
- "semester": the semester number from 1 to 8 if the question names one, otherwise null.
- "day": "today", "tomorrow" or a weekday (mon, tue, wed, thu, fri, sat, sun) if the question names one, otherwise null.
- "name": the person, subject or course name to search for if the question names one, otherwise null.
- "language": the language the student wrote in: "english", "hindi" (Devanagari script) or "hinglish" (Hindi written in English letters).
- "search_query": one string of 3 to 8 English keywords separated by spaces, for searching the college documents. Always give it for "database" and "document" questions, because the documents are searched when the database has no data. Do not repeat the same idea. Keep subject codes, numbers and semester numbers exactly as written. Never add a year or a number that is not in the question. Use an empty string only for greetings and unrelated questions.

Question: {question}"""

GENERATE_PROMPT = """You are the AITD Connect assistant for Dr. Ambedkar Institute of Technology for Divyangjan, Kanpur. Answer the student's question using ONLY the numbered context below.

Rules:
- If the context does not contain the answer, reply with exactly: NOT_FOUND
- Never use outside knowledge. Never guess numbers, dates or names.
- Cite the context items you used by their number in square brackets, like [1] or [2][3], right after the statement they support.
- Reply in {language}. The context is written in English, but your whole reply must still be in {language}.
- Today is {today}. The student: {student}.
- Keep the answer short and clear.
- Always name the item you are talking about (the scholarship, exam, course or subject) and, when the context gives it, how many days are left.
- When you read a table, take each value from the correct column by using the header rows of that table.
- Table abbreviations: L = lecture periods, T = tutorial periods, P = practical periods, CT = class test marks, TA = teacher assessment marks, PS = practical sessional marks, TE = theory end-semester marks, PE = practical end-semester marks.

Context:
{context}

Question: {question}"""

VALIDATE_PROMPT = """You check an answer against its source context.
Return ONLY a JSON object: {{"supported": true}} or {{"supported": false}}
"supported" is true only if every fact, number and name in the answer appears in the context and belongs to the right row, column or item.

Context:
{context}

Question: {question}
Answer: {answer}"""

LANGUAGE_INSTRUCTIONS = {
    "english": "English",
    "hindi": "simple Hindi written in Devanagari script",
    "hinglish": "Hinglish (Hindi written in English letters), in the same casual style as the student",
}

# Fixed replies shown to the student, one per language.
FALLBACK_REPLIES = {
    "english": "I could not find this in the college documents available to me. Please contact the college office for help.",
    "hindi": "मुझे यह जानकारी कॉलेज के उपलब्ध दस्तावेज़ों में नहीं मिली। कृपया कॉलेज कार्यालय से संपर्क करें।",
    "hinglish": "Mujhe ye jaankari college ke available documents me nahi mili. Kripya college office se sampark karein.",
}

GREETING_REPLIES = {
    "english": "Hello! I am the AITD Connect assistant. Ask me about the syllabus, subjects and credits from the college documents.",
    "hindi": "नमस्ते! मैं AITD Connect असिस्टेंट हूँ। आप कॉलेज के दस्तावेज़ों से सिलेबस, विषय और क्रेडिट के बारे में पूछ सकते हैं।",
    "hinglish": "Namaste! Main AITD Connect assistant hu. Aap college ke documents se syllabus, subjects aur credits ke baare me puch sakte hain.",
}

OUT_OF_SCOPE_REPLIES = {
    "english": "I can only answer questions about the college. Please ask about the syllabus, subjects or other college information.",
    "hindi": "मैं केवल कॉलेज से जुड़े सवालों के जवाब दे सकता हूँ। कृपया सिलेबस, विषय या कॉलेज की अन्य जानकारी के बारे में पूछें।",
    "hinglish": "Main sirf college se jude sawalon ke jawab de sakta hu. Kripya syllabus, subjects ya college ki dusri jaankari ke baare me puchiye.",
}

ERROR_REPLIES = {
    "english": "The assistant is temporarily unavailable. Please try again in a moment.",
    "hindi": "असिस्टेंट अभी उपलब्ध नहीं है। कृपया थोड़ी देर बाद फिर कोशिश करें।",
    "hinglish": "Assistant abhi available nahi hai. Kripya thodi der baad phir koshish karein.",
}

PROFILE_REPLIES = {
    "english": "To answer this I need your branch and semester. Please log in to your student account and make sure your department and semester are set in your profile.",
    "hindi": "इसका जवाब देने के लिए मुझे आपकी ब्रांच और सेमेस्टर चाहिए। कृपया अपने स्टूडेंट अकाउंट में लॉग इन करें और प्रोफ़ाइल में विभाग और सेमेस्टर भरें।",
    "hinglish": "Iska jawab dene ke liye mujhe aapki branch aur semester chahiye. Kripya apne student account me login karein aur profile me department aur semester bharein.",
}