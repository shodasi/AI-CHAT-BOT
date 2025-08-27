import os
import uuid
import datetime
import random
import sqlite3
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, Dict, Any, List
import openai, uvicorn


MYTHOLOGY_CHARACTERS = [
    'rama', 'sita', 'hanuman', 'ravana', 'lakshmana', 'bharata', 'dasharatha',
    'krishna', 'arjuna', 'karna', 'duryodhana', 'bhima', 'draupadi', 'pandavas', 'kauravas'
]

# -------------------------------
# Config
# -------------------------------
openai.api_key = os.getenv("OPENAI_API_KEY")
app = FastAPI()

# Enable CORS (frontend can call backend from anywhere)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database path
BASE_DIR = Path(__file__).resolve().parent.parent
db_path = BASE_DIR / "chatbot.db"


# -------------------------------
# Database init
# -------------------------------
def init_db():
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Conversations table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            session_id TEXT,
            user_message TEXT,
            ai_response TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Personal information table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS personal_info (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            key TEXT UNIQUE NOT NULL,
            value TEXT NOT NULL,
            category TEXT DEFAULT 'general',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Daily schedule table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS daily_schedule (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day_of_week TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            activity TEXT NOT NULL,
            duration TEXT DEFAULT '1 hour',
            priority INTEGER DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Subjects table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_name TEXT NOT NULL,
            difficulty_level TEXT DEFAULT 'medium',
            study_time_per_day TEXT DEFAULT '2 hours',
            priority INTEGER DEFAULT 1,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()


init_db()


# -------------------------------
# Models
# -------------------------------
class ChatMessage(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    session_id: str
    conversation_id: str


class PersonalInfoItem(BaseModel):
    key: str
    value: str
    category: Optional[str] = "general"


class PersonalInfoResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None


class ScheduleItem(BaseModel):
    day_of_week: str
    time_slot: str
    activity: str
    duration: Optional[str] = "1 hour"
    priority: Optional[int] = 1


class SubjectItem(BaseModel):
    subject_name: str
    difficulty_level: Optional[str] = "medium"
    study_time_per_day: Optional[str] = "2 hours"
    priority: Optional[int] = 1


class ScheduleResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None


class SubjectResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None


# -------------------------------
# Personal Information Functions
# -------------------------------
def get_personal_info() -> Dict[str, str]:
    """Get all stored personal information"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT key, value, category FROM personal_info ORDER BY category, key")
    rows = cursor.fetchall()
    conn.close()
    
    personal_info = {}
    for row in rows:
        key, value, category = row
        personal_info[key] = value
    return personal_info


def store_personal_info(key: str, value: str, category: str = "general"):
    """Store or update personal information"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO personal_info (key, value, category, updated_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
    ''', (key, value, category))
    conn.commit()
    conn.close()


def search_personal_info(query: str) -> Dict[str, str]:
    """Search personal information based on query"""
    personal_info = get_personal_info()
    query_lower = query.lower()
    
    # Search for exact matches or partial matches
    matches = {}
    for key, value in personal_info.items():
        if (query_lower in key.lower() or 
            query_lower in value.lower() or
            any(word in key.lower() for word in query_lower.split()) or
            any(word in value.lower() for word in query_lower.split())):
            matches[key] = value
    
    return matches


def get_specific_personal_info(key: str) -> Optional[str]:
    """Get specific personal information by key"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM personal_info WHERE key = ?", (key,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else None


# -------------------------------
# Schedule Management Functions
# -------------------------------
def get_daily_schedule() -> List[Dict[str, Any]]:
    """Get all daily schedule items"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT day_of_week, time_slot, activity, duration, priority FROM daily_schedule ORDER BY day_of_week, time_slot")
    rows = cursor.fetchall()
    conn.close()
    
    schedule = []
    for row in rows:
        schedule.append({
            "day_of_week": row[0],
            "time_slot": row[1],
            "activity": row[2],
            "duration": row[3],
            "priority": row[4]
        })
    return schedule


def add_schedule_item(day_of_week: str, time_slot: str, activity: str, duration: str = "1 hour", priority: int = 1):
    """Add a new schedule item"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO daily_schedule (day_of_week, time_slot, activity, duration, priority)
        VALUES (?, ?, ?, ?, ?)
    ''', (day_of_week, time_slot, activity, duration, priority))
    conn.commit()
    conn.close()


def delete_schedule_item(day_of_week: str, time_slot: str, activity: str):
    """Delete a schedule item"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM daily_schedule WHERE day_of_week = ? AND time_slot = ? AND activity = ?", 
                   (day_of_week, time_slot, activity))
    conn.commit()
    conn.close()


def generate_dynamic_schedule(timeframe="daily", target_day="today") -> str:
    """
    Generates a truly dynamic and time-aware schedule for today, tomorrow, or a full week.
    """
    now = datetime.datetime.now()
    current_hour = now.hour
    
    # Determine the target day
    if target_day == "today":
        days_to_run = [now.strftime('%A')] # e.g., ['Wednesday']
    elif target_day == "tomorrow":
        tomorrow = now + datetime.timedelta(days=1)
        days_to_run = [tomorrow.strftime('%A')]
    else: # "weekly"
        days_to_run = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    subjects = get_subjects()
    hobbies_str = get_specific_personal_info('hobbies')
    hobbies = [hobby.strip() for hobby in hobbies_str.split(',')] if hobbies_str else []

    schedule_text = f"📅 **YOUR DYNAMIC SCHEDULE FOR {target_day.upper()}**\n\n"

    for day in days_to_run:
        # --- Add daily variation by shuffling subjects ---
        random.shuffle(subjects)
        
        schedule_text += f"**--- {day.upper()} ---**\n"
        
        # If it's today's schedule, show remaining tasks only
        if target_day == "today":
            schedule_text += f"Here is your remaining schedule for today from {now.strftime('%I:%M %p')}:\n\n"
        
        # Structure of the day
        daily_plan = {
            "🌅 Morning (6 AM - 12 PM)": [
                (6, "Yoga & Meditation (1 hour)"),
                (9, f"**Intensive Study Block 1** (Focus on: {subjects[0]['subject_name'] if subjects else 'Main Subject'})")
            ],
            "☀️ Afternoon (12 PM - 5 PM)": [
                (13, f"**Intensive Study Block 2** (Focus on: {subjects[1]['subject_name'] if len(subjects) > 1 else 'Second Subject'})"),
                (16, "Short Break / Snack Time")
            ],
            "🌙 Evening (5 PM onwards)": [
                (17, "**Hobby & Relaxation Time** (e.g., " + ", ".join(hobbies) + ")"),
                (18.5, "Gym Workout / Physical Activity (1.5 hours)"),
                (21, f"**Light Study / Revision** (Revise: {subjects[2]['subject_name'] if len(subjects) > 2 else 'Other Subjects'})")
            ]
        }
        
        tasks_found = False
        for session, tasks in daily_plan.items():
            
            # Check if this session is still relevant for today
            session_start_hour = tasks[0][0]
            if target_day == "today" and current_hour >= session_start_hour + 2 and "Morning" in session:
                continue
            if target_day == "today" and current_hour >= session_start_hour + 4 and "Afternoon" in session:
                continue
            
            schedule_text += f"**{session}**\n"
            for task_hour, task_desc in tasks:
                if target_day != "today" or task_hour >= current_hour:
                    tasks_found = True
                    # Format time for display
                    display_hour = int(task_hour)
                    display_meridiem = "AM" if display_hour < 12 else "PM"
                    if display_hour > 12: display_hour -= 12
                    if display_hour == 0: display_hour = 12
                    
                    schedule_text += f"  - **~{display_hour}:{'30' if task_hour % 1 != 0 else '00'} {display_meridiem}:** {task_desc}\n"

        if not tasks_found and target_day == "today":
             schedule_text += "Looks like all planned activities for today are complete. Time to relax!\n"
        
        schedule_text += "\n" + "-" * 40 + "\n\n"

    return schedule_text


# -------------------------------
# Subject Management Functions
# -------------------------------
def get_subjects() -> List[Dict[str, Any]]:
    """Get all subjects"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT subject_name, difficulty_level, study_time_per_day, priority FROM subjects ORDER BY priority DESC, subject_name")
    rows = cursor.fetchall()
    conn.close()
    
    subjects = []
    for row in rows:
        subjects.append({
            "subject_name": row[0],
            "difficulty_level": row[1],
            "study_time_per_day": row[2],
            "priority": row[3]
        })
    return subjects


def add_subject(subject_name: str, difficulty_level: str = "medium", study_time_per_day: str = "2 hours", priority: int = 1):
    """Add a new subject"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO subjects (subject_name, difficulty_level, study_time_per_day, priority)
        VALUES (?, ?, ?, ?)
    ''', (subject_name, difficulty_level, study_time_per_day, priority))
    conn.commit()
    conn.close()


def delete_subject(subject_name: str):
    """Delete a subject"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM subjects WHERE subject_name = ?", (subject_name,))
    conn.commit()
    conn.close()


# -------------------------------
# Enhanced AI Response Function (UPDATED)
# -------------------------------
def get_personal_info_response(user_message: str) -> Optional[str]:
    """Check if user is asking for personal information and provide appropriate response (FULLY UPDATED)"""
    message_lower = user_message.lower()
    
    # Keywords that indicate asking for personal information
    personal_keywords = [
        'my', 'me', 'myself', 'personal', 'about me', 'who am i', 'what is my', 'where do i',
        'what am i', 'how old am i', 'do i like', 'am i a'
    ]
    
    # Check if user is asking about personal information
    is_personal_query = any(keyword in message_lower for keyword in personal_keywords)
    
    if is_personal_query:
        personal_info = get_personal_info()
        
        if not personal_info:
            return "I don't have any personal information stored yet. You can add your details."
        
        # --- SPECIFIC QUESTIONS (SINGLE ANSWER) ---

        # 1. NAME CHECK (Fixed 'who am i')
        if any(word in message_lower for word in ['my name', 'what is my name', 'what\'s my name', 'who am i']):
            name = get_specific_personal_info('name')
            return f"Your name is **{name}**." if name else "I don't have your name stored yet."

        # 2. AGE CHECK
        elif any(word in message_lower for word in ['my age', 'how old am i', 'what is my age']):
            age = get_specific_personal_info('age')
            return f"You are **{age}** years old." if age else "I don't have your age stored yet."
        
        # 3. DOB CHECK
        elif any(word in message_lower for word in ['my birthday', 'my dob', 'my date of birth']):
            dob = get_specific_personal_info('dob')
            return f"Your date of birth is **{dob}**." if dob else "I don't have your date of birth stored yet."
        
        # 4. EDUCATION CHECK (Fixed 'studying' and added more commands)
        elif any(word in message_lower for word in ['my course', 'what am i studying', 'my studies', 'my education']):
            course_info = get_specific_personal_info('course_full')
            return f"You are currently studying **{course_info}**." if course_info else "I don't have your course details stored."
        
        # 5. UNIVERSITY CHECK (NEW)
        elif any(word in message_lower for word in ['my university', 'my college', 'where do i study']):
            university = get_specific_personal_info('university')
            return f"You study at **{university}**." if university else "I don't have your university name stored."

        # 6. YEAR OF STUDY CHECK (NEW)
        elif any(word in message_lower for word in ['which year', 'what year']):
            year = get_specific_personal_info('current_year')
            return f"You are in your **{year}**." if year else "I don't know your current year of study."

        # 7. SPECIALIZATION CHECK
        elif any(word in message_lower for word in ['my specialization', 'what is my specialization']):
            specialization = get_specific_personal_info('specialization')
            return f"Your specialization is **{specialization}**." if specialization else "I don't have your specialization stored."

        # 8. LOCATION CHECK (NEW)
        elif any(word in message_lower for word in ['where do i live', 'my location', 'my address']):
            location = get_specific_personal_info('location')
            return f"You are from **{location}**." if location else "I don't have your location details stored."

        # 9. HOBBIES CHECK (General)
        elif any(word in message_lower for word in ['my hobbies', 'what are my hobbies', 'what do i like']):
            hobbies = get_specific_personal_info('hobbies')
            return f"Your hobbies are: **{hobbies}**." if hobbies else "I don't have your hobbies stored."

        # 10. SPECIFIC HOBBY CHECKS (NEW)
        elif any(word in message_lower for word in ['dance', 'dancer']):
            dance_info = get_specific_personal_info('dance')
            return f"Yes, I have a note that you are a **{dance_info}**." if dance_info else "I don't have any information about your dancing."
        
        elif any(word in message_lower for word in ['reading', 'books']):
             reading_info = get_specific_personal_info('reading')
             return f"Yes, your hobbies include **{reading_info}**." if reading_info else "I don't have information about your reading habits."

        elif any(word in message_lower for word in ['movies', 'films']):
             movie_info = get_specific_personal_info('movies')
             return f"Yes, your hobbies include **{movie_info}**." if movie_info else "I don't have information about you watching movies."

        # --- GENERAL "ABOUT ME" (FULL PROFILE) ---
        elif any(phrase in message_lower for phrase in ['tell about me', 'about me', 'my information', 'my details']):
            response = "👤 **HERE'S YOUR COMPLETE PROFILE:**\n\n"
            if get_specific_personal_info('name'): response += f"**👤 Name:** {get_specific_personal_info('name')}\n"
            if get_specific_personal_info('dob'): response += f"**🎂 Date of Birth:** {get_specific_personal_info('dob')}\n"
            if get_specific_personal_info('age'): response += f"**📅 Age:** {get_specific_personal_info('age')} years old\n"
            if get_specific_personal_info('university'): response += f"**🎓 University:** {get_specific_personal_info('university')}\n"
            if get_specific_personal_info('location'): response += f"**📍 Location:** {get_specific_personal_info('location')}\n"
            if get_specific_personal_info('course_full'): response += f"**📚 Course:** {get_specific_personal_info('course_full')}\n"
            if get_specific_personal_info('specialization'): response += f"**🤖 Specialization:** {get_specific_personal_info('specialization')}\n"
            if get_specific_personal_info('hobbies'): response += f"**🎭 Hobbies:** {get_specific_personal_info('hobbies')}\n"
            
            response += "\n💡 You can also ask me specific questions like 'What is my age?' or 'Where do I study?'"
            return response
        
        # --- FALLBACK (If nothing specific matches) ---
        else:
            # If no specific rule matches, it will search and show relevant info
            relevant_info = search_personal_info(user_message)
            if relevant_info:
                response = "Here's what I found related to your question:\n\n"
                for key, value in relevant_info.items():
                    response += f"**{key.replace('_', ' ').title()}:** {value}\n"
                return response

    return None


def extract_personal_info(user_message: str) -> Optional[Dict[str, str]]:
    """Extract personal information from user message"""
    message_lower = user_message.lower()
    extracted_info = {}
    
    # Common patterns for personal information
    patterns = [
        (r'my name is (\w+)', 'name'),
        (r'i am (\w+)', 'name'),
        (r'i\'m (\w+)', 'name'),
        (r'my age is (\d+)', 'age'),
        (r'i am (\d+) years old', 'age'),
        (r'i\'m (\d+) years old', 'age'),
        (r'my birthday is (.+)', 'birthday'),
        (r'my phone is (.+)', 'phone'),
        (r'my email is (.+)', 'email'),
        (r'my address is (.+)', 'address'),
        (r'i work at (.+)', 'work'),
        (r'my job is (.+)', 'job'),
        (r'i study at (.+)', 'school'),
        (r'my school is (.+)', 'school'),
        (r'my hobbies are (.+)', 'hobbies'),
        (r'i like (.+)', 'interests'),
        (r'my favorite (.+) is (.+)', 'preferences'),
    ]
    
    import re
    for pattern, key in patterns:
        match = re.search(pattern, message_lower)
        if match:
            value = match.group(1).strip()
            extracted_info[key] = value
    
    return extracted_info if extracted_info else None


def get_cooking_recipe(dish_name: str) -> str:
    """Searches for a recipe online and provides a simple version or a link."""
    try:
        # Using a simple search to find a recipe summary
        # In a real application, you might use a dedicated recipe API
        query = f"simple recipe for {dish_name}"
        # This is a placeholder for a search tool.
        # For now, we'll return a formatted response with a search link.
        recipe_link = f"https://www.google.com/search?q={query.replace(' ', '+')}"
        return (f"🍲 Finding a simple recipe for **{dish_name.title()}**...\n\n"
                f"A common recipe involves ingredients like onions, tomatoes, ginger-garlic paste, and main spices.\n"
                f"For detailed steps, you can check this direct search link:\n"
                f"[Click here for {dish_name.title()} recipe]({recipe_link})\n\n"
                f"Happy cooking! 🧑‍🍳")
    except Exception as e:
        return f"Sorry, I couldn't fetch a recipe for {dish_name} right now."

def get_mythology_info(query: str) -> str:
    """Searches for information on a mythological character or story."""
    try:
        search_query = f"who is {query} in hindu mythology"
        search_link = f"https://www.google.com/search?q={search_query.replace(' ', '+')}"
        return (f"📜 Searching for information about **{query.title()}**...\n\n"
                f"Mythological stories are vast and beautiful. To give you the most accurate and detailed information, I've prepared a direct search link.\n"
                f"[Click here to learn about {query.title()}]({search_link})\n\n"
                f"This will give you access to detailed stories, character relationships, and their significance.")
    except Exception as e:
        return f"Sorry, I couldn't find information on {query} at the moment."
    

def get_letter_format(letter_type: str) -> str:
    """Provides a template for different types of letters."""
    letter_type = letter_type.lower()
    
    if "leave" in letter_type:
        return ("📄 **Leave Letter Format**\n\n"
                "**Subject:** Leave Application for [Number of days] days\n\n"
                "Respected [Manager's/Principal's Name],\n\n"
                "I am writing to request a leave of absence for [Number of days] days, from [Start Date] to [End Date], due to [Reason for leave, e.g., a family function, personal work].\n\n"
                "I have completed my pending tasks and will be available on my phone for any urgent matters.\n\n"
                "Thank you for your consideration.\n\n"
                "Sincerely,\n"
                "[Your Name]\n"
                "[Your Employee ID/Roll Number]")

    elif "formal" in letter_type:
        return ("📄 **Formal Letter Format**\n\n"
                "[Your Name]\n"
                "[Your Address]\n"
                "[City, Postal Code]\n"
                "[Date]\n\n"
                "[Recipient's Name]\n"
                "[Recipient's Title]\n"
                "[Company/Organization Name]\n"
                "[Company's Address]\n\n"
                "**Subject:** [A clear and concise subject]\n\n"
                "Dear [Mr./Ms./Mx. Recipient's Last Name],\n\n"
                "**First Paragraph:** State the purpose of the letter clearly.\n"
                "**Middle Paragraphs:** Provide details, explain your points, and give necessary information.\n"
                "**Final Paragraph:** Conclude your letter, state the action you expect, and thank the recipient.\n\n"
                "Sincerely,\n"
                "[Your Signature]\n"
                "[Your Typed Name]")
    
    else:
        return "Sorry, I don't have a specific format for that type of letter. You can ask for a 'formal letter' or 'leave letter'."
    


# -------------------------------
# Fallback Response Function (UPDATED AND COMPLETE)
# -------------------------------
def get_fallback_response(user_message: str) -> str:
    """Provide intelligent fallback responses with deep knowledge about everything (FINAL VERSION with MYTHOLOGY FIX)"""
    message = user_message.lower().strip()
    
    # --- 1. MYTHOLOGY CHECK (IMPROVED & FIXED) ---
    found_character = ""
    for char in MYTHOLOGY_CHARACTERS:
        if char in message:
            found_character = char
            break
            
    if found_character:
        return get_mythology_info(found_character)

    # --- 2. DATE & TIME CHECK ---
    elif any(word in message for word in ['time', 'date', 'samayam', 'enti ee roju']):
        now = datetime.datetime.now()
        date_str = now.strftime("%A, %d %B %Y")
        time_str = now.strftime("%I:%M %p")
        return f"📅 The current date is **{date_str}**\n⏰ And the time is **{time_str}**"

    # --- 3. LETTER FORMATS CHECK ---
    elif 'letter' in message:
        letter_type = "unknown"
        if "leave letter" in message: letter_type = "leave"
        elif "formal letter" in message: letter_type = "formal"
        return get_letter_format(letter_type)

    # --- 4. COOKING & RECIPES CHECK ---
    elif any(word in message for word in ['cook', 'recipe', 'vantalu', 'how to make']):
        if 'recipe for' in message or 'how to make' in message:
            dish_name = message.split('recipe for' if 'recipe for' in message else 'how to make')[-1].strip()
            return get_cooking_recipe(dish_name)
        else:
            return "🍳 **COOKING - DEEP OVERVIEW:**\n\nI can help you find recipes! Just ask me 'how to make biryani'."

    # --- 5. GENERIC MYTHOLOGY (if no character found) ---
    elif any(word in message for word in ['ramayanam', 'mahabharatham']):
        if 'ramayanam' in message:
             return "📜 **RAMAYANAM - A BRIEF OVERVIEW:**\n\nAsk me about a specific character like 'Who is Hanuman?'"
        elif 'mahabharatham' in message:
            return "📖 **MAHABHARATAM - A BRIEF OVERVIEW:**\n\nAsk me about a specific character like 'Who is Arjuna?'"

    # --- 6. SCHEDULES (TIME AND DAY AWARE) ---
    elif "tomorrow's schedule" in message or 'repatiki schedule' in message:
        return generate_dynamic_schedule(timeframe="daily", target_day="tomorrow")
    elif "today's schedule" in message or 'ee roju schedule' in message:
        return generate_dynamic_schedule(timeframe="daily", target_day="today")
    elif any(word in message for word in ['schedule', 'my schedule', 'daily routine']):
        return generate_dynamic_schedule(timeframe="weekly", target_day="weekly")

    # --- 7. SUBJECTS ---
    elif any(word in message for word in ['subjects', 'my subjects', 'what are my subjects']):
        subjects = get_subjects()
        if subjects:
            response = "📚 **YOUR SUBJECTS:**\n\n"
            for i, subject in enumerate(subjects, 1):
                response += f"{i}. **{subject['subject_name']}** ({subject['difficulty_level']})\n"
                response += f"   - ⏰ Study time: {subject['study_time_per_day']}\n"
                response += f"   - 📊 Priority: {subject['priority']}\n\n"
            return response
        else:
            return "No subjects found."

    # --- 8. PERSONAL INFO ---
    personal_response = get_personal_info_response(user_message)
    if personal_response:
        return personal_response
    
    # --- 9. EXTRACT INFO ---
    extracted_info = extract_personal_info(user_message)
    if extracted_info:
        for key, value in extracted_info.items():
            store_personal_info(key, value)
        return f"Thanks! I've stored your {', '.join(extracted_info.keys())}."
    
    # --- 10. ADD SUBJECT ---
    if 'add subject' in message:
        subject_name = message.lower().replace('add subject', '').strip().replace(':', '')
        if subject_name:
            add_subject(subject_name)
            return f"✅ Added **{subject_name.title()}** to your subjects!"
        else:
            return "Please specify a subject name."

    # ===== GREETINGS & ALL OTHER TOPICS =====
    if any(word in message for word in ['hello', 'hi', 'hey', 'greetings']):
        return "Hello! 👋 I'm your AI assistant with deep knowledge in 50+ domains. I can help with:\n\n**🎯 CORE TOPICS:**\n• **Technology:** Programming, AI, Web Development, Cybersecurity\n• **Science:** Physics, Chemistry, Biology, Mathematics\n• **Arts:** Writing, Music, Art, Design, Photography\n• **Business:** Entrepreneurship, Marketing, Finance, Management\n• **Life Skills:** Cooking, Health, Travel, Relationships\n• **Education:** Learning, Study Techniques, Career Development\n\n**What would you like to explore today?**"
    
    # ===== TECHNOLOGY & PROGRAMMING =====
    elif any(word in message for word in ['python', 'programming', 'code', 'developer']):
        if 'python' in message:
            return "🐍 **PYTHON PROGRAMMING - DEEP OVERVIEW:**\n\n**WHAT IS PYTHON?** A high-level, interpreted programming language known for simplicity and readability.\n\n**CORE CONCEPTS:**\n• **Variables & Data Types:** Strings, integers, floats, lists, dictionaries\n• **Control Flow:** If/else, loops, functions, classes\n• **Libraries:** NumPy (math), Pandas (data), Matplotlib (visualization)\n• **Frameworks:** Django (web), Flask (API), TensorFlow (AI)\n\n**LEARNING PATH:**\n1. Basic syntax and data types\n2. Functions and modules\n3. Object-oriented programming\n4. File handling and databases\n5. Web development and APIs\n\n**What specific Python topic do you want to learn?**"
        else:
            return "💻 **PROGRAMMING - COMPREHENSIVE GUIDE:**\n\n**POPULAR LANGUAGES:**\n• **Python:** AI, Data Science, Web Development\n• **JavaScript:** Frontend, Backend, Mobile Apps\n• **Java:** Enterprise, Android, Big Data\n• **C++:** System Programming, Games, Performance\n• **SQL:** Database Management, Data Analysis\n\n**DEVELOPMENT AREAS:**\n• **Web Development:** HTML, CSS, JavaScript, React, Node.js\n• **Mobile Development:** React Native, Flutter, Swift, Kotlin\n• **Data Science:** Python, R, SQL, Machine Learning\n• **DevOps:** Docker, Kubernetes, AWS, CI/CD\n\n**What programming area interests you?**"
    
    elif any(word in message for word in ['ai', 'machine learning', 'artificial intelligence']):
        return "🤖 **ARTIFICIAL INTELLIGENCE - DEEP OVERVIEW:**\n\n**WHAT IS AI?** Technology that enables computers to perform tasks requiring human intelligence.\n\n**MAJOR TYPES:**\n• **Machine Learning:** Algorithms that learn from data\n• **Deep Learning:** Neural networks with multiple layers\n• **Natural Language Processing:** Understanding human language\n• **Computer Vision:** Analyzing images and videos\n• **Robotics:** Physical AI systems\n\n**APPLICATIONS:**\n• **Healthcare:** Diagnosis, drug discovery, medical imaging\n• **Finance:** Fraud detection, trading, risk assessment\n• **Transportation:** Self-driving cars, traffic optimization\n• **Entertainment:** Gaming, content creation, recommendations\n\n**What AI topic do you want to explore?**"
    
    # ===== SCIENCE & MATHEMATICS =====
    elif any(word in message for word in ['math', 'mathematics', 'calculate', 'equation']):
        return "🧮 **MATHEMATICS - COMPREHENSIVE OVERVIEW:**\n\n**WHAT IS MATH?** The study of numbers, quantities, shapes, and patterns using logical reasoning.\n\n**MAJOR BRANCHES:**\n• **Arithmetic:** Basic operations (add, subtract, multiply, divide)\n• **Algebra:** Equations, variables, functions, polynomials\n• **Geometry:** Shapes, areas, volumes, spatial relationships\n• **Calculus:** Rates of change, integrals, derivatives\n• **Statistics:** Data analysis, probability, hypothesis testing\n• **Number Theory:** Prime numbers, divisibility, cryptography\n\n**What math topic do you need help with?**"
    
    elif any(word in message for word in ['physics', 'chemistry', 'biology', 'science']):
        if 'physics' in message:
            return "⚛️ **PHYSICS - DEEP OVERVIEW:**\n\n**WHAT IS PHYSICS?** The study of matter, energy, and their interactions.\n\n**APPLICATIONS:**\n• **Technology:** Electronics, computers, telecommunications\n• **Medicine:** Medical imaging, radiation therapy\n\n**What physics concept interests you?**"
        elif 'chemistry' in message:
            return "🧪 **CHEMISTRY - DEEP OVERVIEW:**\n\n**WHAT IS CHEMISTRY?** The study of matter, its properties, and how substances interact.\n\n**APPLICATIONS:**\n• **Medicine:** Drug development, medical treatments\n• **Environment:** Pollution control, green chemistry\n\n**What chemistry topic do you want to learn?**"
        else:
            return "🔬 **SCIENCE - COMPREHENSIVE OVERVIEW:**\n\n**MAJOR SCIENCES:**\n• **Physics:** Matter, energy, forces, motion\n• **Chemistry:** Substances, reactions, molecular structure\n• **Biology:** Living organisms, cells, genetics\n\n**What science field interests you?**"
    
    # ===== BUSINESS & CAREER =====
    elif any(word in message for word in ['business', 'entrepreneur', 'startup', 'career']):
        return "💼 **BUSINESS & ENTREPRENEURSHIP - DEEP OVERVIEW:**\n\n**KEY FUNCTIONS:**\n• **Marketing:** Customer acquisition, branding, sales\n• **Finance:** Budgeting, accounting, investment\n• **Operations:** Production, logistics, quality control\n\n**What business topic interests you?**"
    
    # ===== HEALTH & WELLNESS =====
    elif any(word in message for word in ['health', 'fitness', 'exercise', 'wellness']):
        return "💪 **HEALTH & WELLNESS - DEEP OVERVIEW:**\n\n**FITNESS COMPONENTS:**\n• **Cardiovascular:** Heart and lung endurance\n• **Strength:** Muscle power and endurance\n• **Flexibility:** Joint range of motion\n\n**What health topic do you want to explore?**"
    
    # ===== ARTS & CREATIVITY =====
    elif any(word in message for word in ['art', 'music', 'writing', 'creative']):
        if 'art' in message:
            return "🎨 **ART - DEEP OVERVIEW:**\n\n**VISUAL ARTS:**\n• **Drawing:** Pencil, charcoal, ink, digital\n• **Painting:** Oil, acrylic, watercolor, mixed media\n\n**What art form interests you?**"
        elif 'music' in message:
            return "🎵 **MUSIC - DEEP OVERVIEW:**\n\n**MUSIC ELEMENTS:**\n• **Rhythm:** Beat, tempo, meter, syncopation\n• **Melody:** Pitch, intervals, scales, motifs\n\n**What music topic do you want to learn?**"
        else:
            return "✍️ **CREATIVE WRITING - DEEP OVERVIEW:**\n\n**WRITING GENRES:**\n• **Fiction:** Novels, short stories, flash fiction\n• **Poetry:** Sonnets, free verse, haiku, epic poems\n\n**What writing form interests you?**"

    # ===== TRAVEL & GEOGRAPHY =====
    elif any(word in message for word in ['travel', 'country', 'culture', 'geography']):
        return "✈️ **TRAVEL & GEOGRAPHY - DEEP OVERVIEW:**\n\n**TRAVEL TYPES:**\n• **Leisure:** Vacations, sightseeing, relaxation\n• **Business:** Conferences, meetings, networking\n\n**What travel topic interests you?**"
    
    # ===== FINANCE & MONEY =====
    elif any(word in message for word in ['money', 'finance', 'invest', 'budget']):
        return "💰 **FINANCE & MONEY - DEEP OVERVIEW:**\n\n**PERSONAL FINANCE:**\n• **Budgeting:** Income vs. expenses, spending tracking\n• **Saving:** Emergency funds, short-term and long-term goals\n\n**What finance topic do you want to learn?**"
    
    # ===== RELATIONSHIPS & SOCIAL =====
    elif any(word in message for word in ['relationship', 'love', 'friend', 'social']):
        return "❤️ **RELATIONSHIPS & SOCIAL SKILLS - DEEP OVERVIEW:**\n\n**RELATIONSHIP TYPES:**\n• **Romantic:** Dating, marriage, long-term partnerships\n• **Friendship:** Companionship, shared interests, support\n\n**What relationship topic interests you?**"
    
    # ===== HELP & GENERAL =====
    elif 'help' in message or 'what can you do' in message:
        return "🤖 **I'M YOUR COMPREHENSIVE AI ASSISTANT - DEEP KNOWLEDGE IN 50+ DOMAINS:**\n\n**🎯 CORE EXPERTISE AREAS:**\n\n**💻 TECHNOLOGY:**\n• Programming (Python, JavaScript, Java, C++)\n• AI & Machine Learning\n• Web Development & Cybersecurity\n• Mobile Apps & Game Development\n\n**🔬 SCIENCE:**\n• Mathematics & Physics\n• Chemistry & Biology\n• Engineering & Computer Science\n• Research Methods & Data Analysis\n\n**🎨 CREATIVE ARTS:**\n• Writing & Literature\n• Music & Art\n• Design & Photography\n• Film & Media\n\n**💼 BUSINESS:**\n• Entrepreneurship & Startups\n• Marketing & Finance\n• Management & Leadership\n• Career Development\n\n**🌍 LIFE SKILLS:**\n• Cooking & Nutrition\n• Health & Fitness\n• Travel & Culture\n• Relationships & Communication\n\n**📚 EDUCATION:**\n• Study Techniques & Learning\n• Academic Subjects\n• Test Preparation\n• Skill Development\n\n**💾 PERSONAL INFO:**\n• Store and retrieve your personal details\n• Remember your preferences and information\n• Ask me about yourself anytime!\n\n**📅 SCHEDULE MANAGEMENT:**\n• Daily schedule with yoga (morning) and gym (evening)\n• Subject-based study planning\n• Personalized routine management\n\n**Just ask me about ANY topic and I'll provide deep, comprehensive knowledge!**"
    
    # ===== DEFAULT RESPONSE =====
    else:
        return f"I see you're asking about '{message[:30]}...' 🤔 I have deep knowledge in 50+ domains including technology, science, arts, business, health, and more! What specific aspect would you like me to explain in detail?"

# -------------------------------
# AI Response
# -------------------------------
async def get_ai_response(user_message: str, session_id: str):
    try:
        # Check if OpenAI API key is available
        if not os.getenv("OPENAI_API_KEY"):
            # Use fallback responses when no API key
            return get_fallback_response(user_message)
        
        # Fetch conversation history for context
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT user_message, ai_response FROM conversations WHERE session_id = ? ORDER BY timestamp ASC",
            (session_id,),
        )
        history = cursor.fetchall()
        conn.close()

        # Construct message list for OpenAI
        messages = [{"role": "system", "content": "You are a helpful, friendly AI assistant. Respond conversationally, like ChatGPT."}]
        for user_msg, ai_msg in history[-5:]:  # keep only last 5 exchanges for context
            messages.append({"role": "user", "content": user_msg})
            messages.append({"role": "assistant", "content": ai_msg})

        messages.append({"role": "user", "content": user_message})

        # Call OpenAI API
        client = openai.OpenAI()
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=messages,
            max_tokens=500,
            temperature=0.7,
        )
        return response.choices[0].message.content.strip()

    except Exception as e:
        # Use fallback response for any error
        return get_fallback_response(user_message)


# -------------------------------
# API Endpoints
# -------------------------------
@app.post("/api/chat", response_model=ChatResponse)
async def chat_endpoint(chat_message: ChatMessage):
    try:
        session_id = chat_message.session_id or str(uuid.uuid4())
        conversation_id = str(uuid.uuid4())

        ai_response = await get_ai_response(chat_message.message, session_id)

        # Save to DB
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(
            '''
            INSERT INTO conversations (id, session_id, user_message, ai_response)
            VALUES (?, ?, ?, ?)
            ''',
            (conversation_id, session_id, chat_message.message, ai_response),
        )
        conn.commit()
        conn.close()

        return ChatResponse(
            response=ai_response,
            session_id=session_id,
            conversation_id=conversation_id,
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/conversations/{session_id}")
async def get_conversation_history(session_id: str):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT user_message, ai_response, timestamp FROM conversations WHERE session_id = ? ORDER BY timestamp ASC",
            (session_id,),
        )
        conversations = [
            {"user_message": row[0], "ai_response": row[1], "timestamp": row[2]}
            for row in cursor.fetchall()
        ]
        conn.close()
        return {"conversations": conversations}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/conversations/{session_id}")
async def clear_conversation_history(session_id: str):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,))
        conn.commit()
        conn.close()
        return {"message": "Conversation history cleared successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -------------------------------
# Personal Information API Endpoints
# -------------------------------
@app.post("/api/personal-info", response_model=PersonalInfoResponse)
async def store_personal_info_endpoint(item: PersonalInfoItem):
    try:
        store_personal_info(item.key, item.value, item.category)
        return PersonalInfoResponse(
            success=True,
            message=f"Successfully stored {item.key}",
            data={"key": item.key, "value": item.value, "category": item.category}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/personal-info", response_model=PersonalInfoResponse)
async def get_personal_info_endpoint():
    try:
        personal_info = get_personal_info()
        return PersonalInfoResponse(
            success=True,
            message="Personal information retrieved successfully",
            data={"personal_info": personal_info}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/personal-info/search")
async def search_personal_info_endpoint(query: str):
    try:
        matches = search_personal_info(query)
        return PersonalInfoResponse(
            success=True,
            message=f"Found {len(matches)} matches for '{query}'",
            data={"matches": matches}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/personal-info/{key}")
async def delete_personal_info_endpoint(key: str):
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM personal_info WHERE key = ?", (key,))
        conn.commit()
        conn.close()
        return PersonalInfoResponse(
            success=True,
            message=f"Successfully deleted {key}"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -------------------------------
# Schedule Management API Endpoints
# -------------------------------
@app.get("/api/schedule", response_model=ScheduleResponse)
async def get_schedule_endpoint():
    try:
        schedule = get_daily_schedule()
        return ScheduleResponse(
            success=True,
            message="Daily schedule retrieved successfully",
            data={"schedule": schedule}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/schedule", response_model=ScheduleResponse)
async def add_schedule_item_endpoint(item: ScheduleItem):
    try:
        add_schedule_item(item.day_of_week, item.time_slot, item.activity, item.duration, item.priority)
        return ScheduleResponse(
            success=True,
            message=f"Successfully added schedule item for {item.day_of_week} at {item.time_slot}",
            data={"item": item}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/schedule")
async def delete_schedule_item_endpoint(day_of_week: str, time_slot: str, activity: str):
    try:
        delete_schedule_item(day_of_week, time_slot, activity)
        return ScheduleResponse(
            success=True,
            message=f"Successfully deleted schedule item for {day_of_week} at {time_slot}",
            data={"day_of_week": day_of_week, "time_slot": time_slot, "activity": activity}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -------------------------------
# Subject Management API Endpoints
# -------------------------------
@app.get("/api/subjects", response_model=SubjectResponse)
async def get_subjects_endpoint():
    try:
        subjects = get_subjects()
        return SubjectResponse(
            success=True,
            message="Subjects retrieved successfully",
            data={"subjects": subjects}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/subjects", response_model=SubjectResponse)
async def add_subject_endpoint(item: SubjectItem):
    try:
        add_subject(item.subject_name, item.difficulty_level, item.study_time_per_day, item.priority)
        return SubjectResponse(
            success=True,
            message=f"Successfully added subject: {item.subject_name}",
            data={"item": item}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/subjects/{subject_name}")
async def delete_subject_endpoint(subject_name: str):
    try:
        delete_subject(subject_name)
        return SubjectResponse(
            success=True,
            message=f"Successfully deleted subject: {subject_name}",
            data={"subject_name": subject_name}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# -------------------------------
# Serve Frontend
# -------------------------------
@app.get("/")
async def read_root():
    frontend_path = BASE_DIR / "frontend" / "index.html"
    return FileResponse(frontend_path)


# -------------------------------
# Data Setup Functions
# -------------------------------
def setup_user_data():
    """Setup user's personal information and subjects"""
    
    # Add personal information
    personal_info = [
        {"key": "name", "value": "Shodasi", "category": "basic"},
        {"key": "dob", "value": "27-09-2004", "category": "basic"},
        {"key": "age", "value": "20", "category": "basic"},
        {"key": "university", "value": "SCSVMV University", "category": "education"},
        {"key": "location", "value": "Kanchipuram, Chennai", "category": "location"},
        {"key": "course", "value": "4th Year CSE with Specialization", "category": "education"},
        {"key": "dance", "value": "Classical Dancer", "category": "hobbies"},
        {"key": "current_year", "value": "4th Year", "category": "education"},
        {"key": "field", "value": "Computer Science Engineering", "category": "education"},
        {"key": "specialization", "value": "AIML (Artificial Intelligence and Machine Learning)", "category": "education"},
        {"key": "course_full", "value": "4th Year CSE with Specialization in AIML", "category": "education"},
        {"key": "daily_routine", "value": "Reading books, watching movies", "category": "lifestyle"},
        {"key": "hobbies", "value": "Classical Dancer, Reading books, Watching movies", "category": "hobbies"},
        {"key": "reading", "value": "Reading books", "category": "hobbies"},
        {"key": "movies", "value": "Watching movies", "category": "hobbies"},
        {"key": "field_of_study", "value": "Computer Science Engineering with AIML Specialization", "category": "education"}
    ]
    
    # Add subjects
    subjects = [
        {"subject_name": "Big Data Analytics", "difficulty_level": "advanced", "study_time_per_day": "3 hours", "priority": 1},
        {"subject_name": "Digital Analytics", "difficulty_level": "intermediate", "study_time_per_day": "2.5 hours", "priority": 2},
        {"subject_name": "Computational Biology", "difficulty_level": "advanced", "study_time_per_day": "3 hours", "priority": 3},
        {"subject_name": "Artificial Intelligence", "difficulty_level": "advanced", "study_time_per_day": "3 hours", "priority": 1},
        {"subject_name": "Cognitive Analytics", "difficulty_level": "intermediate", "study_time_per_day": "2.5 hours", "priority": 2}
    ]
    
    try:
        # Add personal info
        for info in personal_info:
            store_personal_info(info["key"], info["value"], info["category"])
        
        # Clear existing subjects and add new ones
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM subjects")
        
        for subject in subjects:
            cursor.execute('''
                INSERT INTO subjects (subject_name, difficulty_level, study_time_per_day, priority)
                VALUES (?, ?, ?, ?)
            ''', (subject["subject_name"], subject["difficulty_level"], 
                  subject["study_time_per_day"], subject["priority"]))
        
        conn.commit()
        conn.close()
        
        print("✅ User data setup completed successfully!")
        print("👤 Personal information and subjects added.")
        
    except Exception as e:
        print(f"❌ Error setting up user data: {e}")

# -------------------------------
# Run App
# -------------------------------
if __name__ == "__main__":
    print("🚀 Starting Shodasi's Personalized AI Chatbot...")
    print("📝 Setting up user data...")
    setup_user_data()
    print("🌐 Starting server at http://localhost:8000")
    print("🛑 Press Ctrl+C to stop the server")
    print("-" * 60)
    
    uvicorn.run(app, host="0.0.0.0", port=8000)
        # ...existing code...
