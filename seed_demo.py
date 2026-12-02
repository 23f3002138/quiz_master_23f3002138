"""Create a demo database with sample subjects, quizzes, users and scores.

Used by the live demo (Vercel), where the database lives in /tmp and is
rebuilt whenever a fresh server instance starts. Run locally with:

    python seed_demo.py
"""
import time
from datetime import date, timedelta

from extensions import db
from models import User, Subject, Chapter, Quiz, Question, Score

DEMO_ADMIN = ("admin", "admin")
DEMO_USER = ("demo", "Demo@123")

# subject -> chapters -> quizzes -> questions (question, 4 options, correct 1-4)
CONTENT = {
    ("Python", "Core Python programming"): {
        ("Basics", "Syntax, types, control flow", "Easy"): {
            "Python Basics": [
                ("Which keyword defines a function?", ["func", "def", "lambda", "fn"], 2),
                ("What is the type of 3/2 in Python 3?", ["int", "float", "str", "complex"], 2),
                ("Which of these is immutable?", ["list", "dict", "tuple", "set"], 3),
                ("len('hello') returns?", ["4", "5", "6", "Error"], 2),
                ("Which starts a comment?", ["//", "#", "--", "/*"], 2),
            ],
        },
        ("Data Structures", "Lists, dicts, sets", "Medium"): {
            "Collections": [
                ("Which method adds to a list's end?", ["add", "push", "append", "insert"], 3),
                ("Dict keys must be?", ["Hashable", "Strings", "Sorted", "Unique ints"], 1),
                ("set([1,1,2]) has how many items?", ["1", "2", "3", "0"], 2),
                ("[1,2,3][-1] is?", ["1", "2", "3", "Error"], 3),
            ],
        },
    },
    ("Statistics", "Foundations of data science"): {
        ("Descriptive Stats", "Mean, median, spread", "Easy"): {
            "Central Tendency": [
                ("Median of 1, 3, 9?", ["3", "4.3", "9", "1"], 1),
                ("Mode is the value that is?", ["Middle", "Most frequent", "Largest", "Average"], 2),
                ("Mean of 2, 4, 6?", ["3", "4", "5", "6"], 2),
                ("Which is robust to outliers?", ["Mean", "Range", "Median", "Variance"], 3),
            ],
        },
        ("Probability", "Events and distributions", "Medium"): {
            "Probability 101": [
                ("P(heads) for a fair coin?", ["0.25", "0.5", "0.75", "1"], 2),
                ("P(A) + P(not A) = ?", ["0", "0.5", "1", "2"], 3),
                ("A fair die shows 6 with P = ?", ["1/2", "1/3", "1/6", "1/12"], 3),
            ],
        },
    },
    ("Physics", "Mechanics essentials"): {
        ("Kinematics", "Motion in one dimension", "Medium"): {
            "Motion Quiz": [
                ("SI unit of acceleration?", ["m/s", "m/s^2", "N", "J"], 2),
                ("Slope of a v-t graph gives?", ["Distance", "Speed", "Acceleration", "Force"], 3),
                ("g near Earth is about?", ["9.8 m/s^2", "1 m/s^2", "98 m/s^2", "0.98 m/s^2"], 1),
            ],
        },
    },
}


def seed():
    db.drop_all()
    db.create_all()

    admin = User(username=DEMO_ADMIN[0], full_name="Admin User", email="admin@example.com", is_admin=True)
    admin.set_password(DEMO_ADMIN[1])
    demo = User(username=DEMO_USER[0], full_name="Demo Student", email="demo@example.com", qualification="B.Tech")
    demo.set_password(DEMO_USER[1])
    db.session.add_all([admin, demo])

    quizzes = []
    for (s_name, s_desc), chapters in CONTENT.items():
        subject = Subject(name=s_name, description=s_desc, status=True)
        db.session.add(subject)
        for (c_name, c_desc, level), quiz_map in chapters.items():
            chapter = Chapter(name=c_name, description=c_desc, difficulty_level=level, subject=subject)
            db.session.add(chapter)
            for q_name, questions in quiz_map.items():
                quiz = Quiz(
                    name=q_name,
                    no_of_question=len(questions),
                    marks=len(questions) * 2,
                    date=date.today() - timedelta(days=len(quizzes)),
                    time=10,
                    remark="Sample quiz",
                    chapter=chapter,
                )
                db.session.add(quiz)
                quizzes.append(quiz)
                for text, opts, correct in questions:
                    db.session.add(Question(
                        question_name=text,
                        option1=opts[0], option2=opts[1], option3=opts[2], option4=opts[3],
                        correct_option=str(correct),
                        quiz=quiz,
                    ))
    db.session.flush()

    # A few past attempts so the summary charts have data.
    now = int(time.time())
    # Oldest quizzes only, so the newest ones stay open to attempt.
    for i, quiz in enumerate(quizzes[-2:]):
        db.session.add(Score(
            user_id=demo.id,
            quiz_id=quiz.id,
            marks=quiz.marks * (0.6 + 0.1 * i),
            timestamp=now - (i + 1) * 86400 * 9,
            time_taken=120 + 40 * i,
        ))
    db.session.commit()


if __name__ == "__main__":
    from app import app

    with app.app_context():
        seed()
        print("Demo database ready.")
