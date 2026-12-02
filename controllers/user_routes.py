from importlib.metadata import requires
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import login_user, logout_user, login_required, current_user
from models import db, User, Subject, Chapter, Quiz, Question, Score
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime, timedelta
from sqlalchemy import func, and_, or_
import re
import time

user_bp = Blueprint("user", __name__)


def validate_password(password):
    """Validate password strength"""
    if len(password) < 8:
        return False, "Password must be at least 8 characters long"
    if not re.search("[a-z]", password):
        return False, "Password must contain lowercase letters"
    if not re.search("[A-Z]", password):
        return False, "Password must contain uppercase letters"
    if not re.search("[0-9]", password):
        return False, "Password must contain numbers"
    if not re.search('[!@#$%^&*(),.?":{}|<>]', password):
        return False, "Password must contain at least one special character"
    return True, "Password is strong"


@user_bp.route("/")
def index():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.admin"))
        return redirect(url_for("user.home"))
    stats = {
        "subjects": Subject.query.count(),
        "quizzes": Quiz.query.count(),
        "questions": Question.query.count(),
    }
    return render_template("landing.html", stats=stats)


# One-click sign-in for the public demo (accounts created by seed_demo.py).
DEMO_ACCOUNTS = {"student": "demo", "admin": "admin"}


def create_guest_student(username=None):
    """Each demo visitor gets a fresh student copied from the demo account,
    so every quiz can be attempted (a quiz may be taken once per user)."""
    import secrets

    template = User.query.filter_by(username=DEMO_ACCOUNTS["student"]).first()
    if not template:
        return None
    username = username or f"guest_{secrets.token_hex(3)}"
    tag = username.removeprefix("guest_")
    guest = User(
        username=username,
        full_name="Guest Student",
        email=f"guest_{tag}@example.com",
        password_hash=template.password_hash,
        qualification=template.qualification,
    )
    db.session.add(guest)
    db.session.flush()
    # Keep two past attempts so the history and charts are not empty.
    for s in Score.query.filter_by(user_id=template.id).order_by(Score.timestamp).limit(2):
        db.session.add(Score(user_id=guest.id, quiz_id=s.quiz_id, marks=s.marks,
                             timestamp=s.timestamp, time_taken=s.time_taken))
    db.session.commit()
    return guest


@user_bp.route("/demo/<role>")
def demo_login(role):
    if role == "student":
        user = create_guest_student()
    else:
        username = DEMO_ACCOUNTS.get(role)
        user = User.query.filter_by(username=username).first() if username else None
    if not user:
        flash("Demo account not available.", "error")
        return redirect(url_for("user.login"))
    login_user(user)
    flash(f"You are exploring the demo as {user.full_name}.", "success")
    return redirect(url_for("admin.admin") if user.is_admin else url_for("user.home"))


@user_bp.route("/login")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("user.home"))
    next_url = request.args.get("next")
    return render_template("login.html", next=next_url)


@user_bp.route("/login", methods=["POST"])
def login_post():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for("admin.admin"))
        return redirect(url_for("user.home"))

    username = request.form.get("username").strip()
    password = request.form.get("password")
    remember = request.form.get("remember", False)
    next_url = request.form.get("next")

    if not username or not password:
        flash("Please fill all fields", "error")
        return redirect(url_for("user.login"))

    user = User.query.filter_by(username=username).first()

    if not user or not user.check_password(password):
        flash("Invalid username or password", "error")
        return redirect(url_for("user.login"))

    login_user(user, remember=remember)
    flash(f"Welcome back, {user.full_name}!", "success")

    if next_url and not next_url.startswith("/"):
        next_url = None

    if user.is_admin:
        return redirect(next_url or url_for("admin.admin"))
    return redirect(next_url or url_for("user.home"))


@user_bp.route("/register")
def register():
    return render_template("register.html")


@user_bp.route("/register", methods=["POST"])
def register_post():
    username = request.form.get("username").strip()
    password = request.form.get("password")
    confirm_password = request.form.get("confirm_password")
    full_name = request.form.get("full_name").strip()
    qualification = request.form.get("qualification").strip()
    dob = request.form.get("date")
    email = request.form.get("email", "").strip()  # Get email, default to empty string if not provided

    if not all([username, password, confirm_password, full_name, qualification]):
        flash("Please fill all required fields", "error")
        return redirect(url_for("user.register"))

    if password != confirm_password:
        flash("Passwords do not match", "error")
        return redirect(url_for("user.register"))

    if not re.match("^[a-zA-Z0-9_.-]+$", username):
        flash(
            "Username can only contain letters, numbers, dots, dashes and underscores",
            "error",
        )
        return redirect(url_for("user.register"))

    if len(username) < 3 or len(username) > 50:
        flash("Username must be between 3 and 50 characters", "error")
        return redirect(url_for("user.register"))

    # Validate email if provided
    if email:
        if not re.match(r"[^@]+@[^@]+\.[^@]+", email):
            flash("Please enter a valid email address", "error")
            return redirect(url_for("user.register"))
        if User.query.filter_by(email=email).first():
            flash("Email already registered", "error")
            return redirect(url_for("user.register"))

    is_valid, msg = validate_password(password)
    if not is_valid:
        flash(msg, "error")
        return redirect(url_for("user.register"))

    if User.query.filter_by(username=username).first():
        flash("Username already exists", "error")
        return redirect(url_for("user.register"))

    try:
        new_user = User(
            username=username,
            password_hash=generate_password_hash(password),
            full_name=full_name,
            qualification=qualification,
            dob=dob,
            email=email if email else None,  # Set email to None if empty string
        )
        db.session.add(new_user)
        db.session.commit()
        flash("Registration successful! Please login.", "success")
        return redirect(url_for("user.login"))
    except Exception as e:
        db.session.rollback()
        flash(f"An error occurred during registration: {str(e)}", "error")
        return redirect(url_for("user.register"))


@user_bp.route("/logout")
def logout():
    logout_user()
    flash("You have been logged out successfully", "success")
    return redirect(url_for("user.login"))


@user_bp.route("/profile")
@login_required
def profile():
    return render_template("profile.html", user=current_user)


@user_bp.route("/profile", methods=["POST"])
@login_required
def profile_post():
    username = request.form.get("username").strip()
    cpassword = request.form.get("cpassword")
    password = request.form.get("password")
    full_name = request.form.get("full_name").strip()
    dob = request.form.get("date")
    qualification = request.form.get("qualification").strip()

    if not all([username, cpassword, password, full_name, qualification]):
        flash("Please fill all fields", "error")
        return redirect(url_for("user.profile"))

    if not current_user.check_password(cpassword):
        flash("Incorrect current password!", "error")
        return redirect(url_for("user.profile"))

    if username != current_user.username:
        if User.query.filter_by(username=username).first():
            flash("Username already exists", "error")
            return redirect(url_for("user.profile"))

    is_valid, msg = validate_password(password)
    if not is_valid:
        flash(msg, "error")
        return redirect(url_for("user.profile"))

    try:
        current_user.username = username
        current_user.password_hash = generate_password_hash(password)
        current_user.full_name = full_name
        current_user.dob = dob
        current_user.qualification = qualification
        db.session.commit()
        flash("Profile updated successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating profile: {str(e)}", "error")

    return redirect(url_for("user.profile"))


@user_bp.route("/search")
@login_required
def search():
    search_query = request.args.get('q', '').strip()
    source = request.args.get('source', 'quiz')
    
    if not search_query:
        flash('Please enter a search term', 'warning')
        return redirect(url_for('user.home'))
    
    if current_user.is_admin:
        if source == "subjects":
            subjects = Subject.query.filter(Subject.name.ilike(f"%{search_query}%")).order_by(Subject.name).all()
            return render_template("admin.html", subjects=subjects, user=current_user, source=source)
        elif source == "quiz":
            quizzes = Quiz.query.filter(Quiz.name.ilike(f"%{search_query}%")).order_by(Quiz.date.desc()).all()
            return render_template("quiz.html", quizzes=quizzes, user=current_user, source=source)
        elif source == "users":
            users = User.query.filter(User.username.ilike(f"%{search_query}%")).order_by(User.username).all()
            return render_template("user_data.html", users=users, user=current_user, source=source)
        elif source == "chapters":
            chapters = Chapter.query.filter(Chapter.name.ilike(f"%{search_query}%")).order_by(Chapter.name).all()
            return render_template("admin.html", chapters=chapters, user=current_user, source=source)
    else:
        if source == "subjects":
            quizzes = Quiz.query.join(Chapter, Quiz.chapter_id == Chapter.id)\
                .join(Subject, Chapter.subject_id == Subject.id)\
                .filter(Subject.name.ilike(f"%{search_query}%"))\
                .order_by(Quiz.date.desc()).all()
            return render_template("index.html", quizzes=quizzes, user=current_user, source=source, search_query=search_query)
        elif source == "quiz":
            quizzes = Quiz.query.filter(Quiz.name.ilike(f"%{search_query}%"))\
                .order_by(Quiz.date.desc()).all()
            return render_template("index.html", quizzes=quizzes, user=current_user, source=source, search_query=search_query)
        elif source == "chapters":
            quizzes = Quiz.query.join(Chapter, Quiz.chapter_id == Chapter.id)\
                .filter(Chapter.name.ilike(f"%{search_query}%"))\
                .order_by(Quiz.date.desc()).all()
            return render_template("index.html", quizzes=quizzes, user=current_user, source=source, search_query=search_query)
        elif source == "dates":
            try:
                # Handle date format YYYY-MM-DD
                search_date = datetime.strptime(search_query, "%Y-%m-%d").date()
                quizzes = Quiz.query.filter(func.date(Quiz.date) == search_date)\
                    .order_by(Quiz.date.desc()).all()
                return render_template("index.html", quizzes=quizzes, user=current_user, source=source, search_query=search_query)
            except ValueError:
                flash("Invalid date format. Please use YYYY-MM-DD", "error")
                return redirect(url_for("user.home"))
    
    # Default fallback if no valid source is provided
    flash("Invalid search source", "error")
    return redirect(url_for("user.home"))


@user_bp.route("/quiz/<int:id>/view")
@login_required
def view_quiz(id):
    quiz = Quiz.query.get_or_404(id)
    chapter = Chapter.query.get(quiz.chapter_id)
    subject = Subject.query.get(chapter.subject_id)

    # Check if user has already taken this quiz
    existing_score = Score.query.filter_by(user_id=current_user.id, quiz_id=id).first()
    return render_template(
        "view_quiz.html",
        quiz=quiz,
        chapter=chapter,
        subject=subject,
        user=current_user,
        existing_score=existing_score,
    )


@user_bp.route("/quiz/<int:id>/start")
@login_required
def start_quiz(id):
    quiz = Quiz.query.get_or_404(id)
    questions = Question.query.filter_by(quiz_id=id).all()

    if not questions:
        flash("This quiz has no questions yet.", "warning")
        return redirect(url_for("user.view_quiz", id=id))

    # Check if user has already taken this quiz
    existing_score = Score.query.filter_by(user_id=current_user.id, quiz_id=id).first()
    if existing_score:
        flash("You have already taken this quiz.", "warning")
        return redirect(url_for("user.view_quiz", id=id))

    # Initialize quiz session
    session["quiz_id"] = id
    session["current_question"] = 0
    session["answers"] = {}
    session["start_time"] = int(time.time())

    return render_template(
        "take_quiz.html", quiz=quiz, questions=questions, user=current_user
    )

@user_bp.route("/quiz/<int:id>/save", methods=["POST"])
@login_required
def save_answer(id):
    answers = {}
    quiz = Quiz.query.get_or_404(id)
    no_question = quiz.no_of_question
    wrong_answers = 0
    correct_answers = 0

    answer_keys = [key for key in request.form.keys() if key.startswith("answer_")]

    for answer_key in answer_keys:
        question_number = int(answer_key.split("_")[1])
        answers[question_number] = request.form.get(answer_key)

    score = 0
    options = {"A": 1, "B": 2, "C": 3, "D": 4}

    for question_id in answers.keys():
        question = Question.query.get(question_id)
        if not question:
            flash(f"Question {question_id} not found", "error")
            return redirect(url_for("user.start_quiz", id=id))

        # correct_option stores the option number (1-4, or A-D in older data).
        # The answer arrives as "option<n>" (take_quiz.html) or as the option's text.
        correct_index = options.get(question.correct_option, question.correct_option)
        correct_text = getattr(question, f"option{correct_index}", None)
        answer = answers[question_id]
        if answer == f"option{correct_index}" or (correct_text is not None and answer == correct_text):
            correct_answers += 1
            score += 1
        else:
            wrong_answers += 1

    # Calculate marks based on correct answers
    marks = (score / no_question) * quiz.marks
    
    # Calculate time taken
    time_spent = 0
    if "start_time" in session:
        time_spent = int(time.time()) - session.get("start_time", 0)
        
    # Create and save the score record to database
    try:
        new_score = Score(
            user_id=current_user.id,
            quiz_id=id,
            marks=marks,
            timestamp=int(time.time()),
            time_taken=time_spent
        )
        db.session.add(new_score)
        db.session.commit()
        flash("Your quiz score has been saved!", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error saving quiz score: {str(e)}", "error")
    
    # Clear quiz session data
    if "quiz_id" in session:
        del session["quiz_id"]
    if "current_question" in session:
        del session["current_question"]
    if "answers" in session:
        del session["answers"]
    if "start_time" in session:
        del session["start_time"]

    return render_template(
        "quiz_result.html",
        score=score,
        no_question=no_question,
        marks=marks,
        quiz=quiz,
        user=current_user,
        correct_answers=correct_answers,
        wrong_answers=wrong_answers,
        time_spent=time_spent
    )

@user_bp.route("/user_summary")
@login_required
def user_summary():
    # Get quiz counts by subject
    subject_quiz_counts = (
        db.session.query(
            Subject.name.label("subject_name"), func.count(Score.id).label("quiz_count")
        )
        .join(Quiz, Quiz.id == Score.quiz_id)
        .join(Chapter, Chapter.id == Quiz.chapter_id)
        .join(Subject, Subject.id == Chapter.subject_id)
        .filter(Score.user_id == current_user.id)
        .group_by(Subject.name)
        .all()
    )

    # Get monthly attempts
    month_attempts = (
        db.session.query(
            func.strftime("%m", func.datetime(Score.timestamp, "unixepoch")).label(
                "month"
            ),
            func.count(Score.id).label("attempts"),
        )
        .filter(Score.user_id == current_user.id)
        .group_by("month")
        .all()
    )

    # Get average scores by subject
    subject_avg_scores = (
        db.session.query(
            Subject.name.label("subject_name"), func.avg(Score.marks).label("avg_score")
        )
        .join(Quiz, Quiz.id == Score.quiz_id)
        .join(Chapter, Chapter.id == Quiz.chapter_id)
        .join(Subject, Subject.id == Chapter.subject_id)
        .filter(Score.user_id == current_user.id)
        .group_by(Subject.name)
        .all()
    )

    # Get top scores by subject
    subject_top_scores = (
        db.session.query(
            Subject.name.label("subject_name"),
            func.max(Score.marks).label("top_score")
        )
        .join(Quiz, Quiz.id == Score.quiz_id)
        .join(Chapter, Chapter.id == Quiz.chapter_id)
        .join(Subject, Subject.id == Chapter.subject_id)
        .filter(Score.user_id == current_user.id)
        .group_by(Subject.name)
        .all()
    )

    subjects = [item.subject_name for item in subject_quiz_counts]
    quiz_counts = [item.quiz_count for item in subject_quiz_counts]
    months = [item.month for item in month_attempts]
    attempts = [item.attempts for item in month_attempts]
    avg_scores = [round(item.avg_score, 2) for item in subject_avg_scores]
    top_scores = [round(item.top_score, 2) for item in subject_top_scores]

    # Calculate weighted average based on quiz counts
    total_quizzes = sum(quiz_counts)
    weighted_avg = 0
    if total_quizzes > 0:
        for i in range(len(subjects)):
            weighted_avg += avg_scores[i] * (quiz_counts[i] / total_quizzes)

    return render_template(
        "user_summary.html",
        user=current_user,
        subjects=subjects,
        quiz_counts=quiz_counts,
        months=months,
        attempts=attempts,
        avg_scores=avg_scores,
        top_scores=top_scores,
        weighted_avg=round(weighted_avg, 1)  # New weighted average
    )


@user_bp.route("/home")
@login_required
def home():
    # Get all available quizzes
    quizzes = Quiz.query.order_by(Quiz.date.desc()).all()
    
    # Get recent scores with quiz information
    recent_scores = db.session.query(
        Score,
        Quiz.name.label('quiz_name'),
        Quiz.marks.label('max_marks')
    ).join(
        Quiz, Score.quiz_id == Quiz.id
    ).filter(
        Score.user_id == current_user.id
    ).order_by(
        Score.timestamp.desc()
    ).limit(5).all()
    
    # Format the scores for the template
    formatted_scores = []
    for score, quiz_name, max_marks in recent_scores:
        score.quiz_name = quiz_name
        score.max_marks = max_marks
        formatted_scores.append(score)
    
    return render_template(
        "index.html",
        quizzes=quizzes,
        recent_scores=formatted_scores,
        user=current_user
    )


@user_bp.route("/edit_profile", methods=["GET", "POST"])
@login_required
def edit_profile():
    if request.method == "POST":
        try:
            current_user.full_name = request.form.get("full_name").strip()
            current_user.qualification = request.form.get("qualification").strip()
            current_user.dob = request.form.get("date_of_birth")

            db.session.commit()
            flash("Profile updated successfully!", "success")
            return redirect(url_for("user.profile"))
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating profile: {str(e)}", "error")
            return redirect(url_for("user.edit_profile"))

    return render_template("edit_profile.html", user=current_user)


@user_bp.route("/change_password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current_password = request.form.get("current_password")
        new_password = request.form.get("new_password")
        confirm_password = request.form.get("confirm_password")

        if not all([current_password, new_password, confirm_password]):
            flash("Please fill all fields", "error")
            return redirect(url_for("user.change_password"))

        if not current_user.check_password(current_password):
            flash("Current password is incorrect", "error")
            return redirect(url_for("user.change_password"))

        if new_password != confirm_password:
            flash("New passwords do not match", "error")
            return redirect(url_for("user.change_password"))

        is_valid, msg = validate_password(new_password)
        if not is_valid:
            flash(msg, "error")
            return redirect(url_for("user.change_password"))

        try:
            current_user.password_hash = generate_password_hash(new_password)
            db.session.commit()
            flash("Password changed successfully!", "success")
            return redirect(url_for("user.profile"))
        except Exception as e:
            db.session.rollback()
            flash(f"Error changing password: {str(e)}", "error")
            return redirect(url_for("user.change_password"))

    return render_template("change_password.html", user=current_user)


@user_bp.route('/my-scores')
@login_required
def my_scores():
    # Get all scores for the current user
    user_scores = Score.query.filter_by(user_id=current_user.id).order_by(Score.timestamp.desc()).all()
    
    # Group scores by quiz
    quiz_scores = {}
    for score in user_scores:
        quiz = Quiz.query.get(score.quiz_id)
        if not quiz:
            continue
            
        quiz_id = score.quiz_id
        if quiz_id not in quiz_scores:
            quiz_scores[quiz_id] = {
                'quiz': quiz,
                'attempts': []
            }
        quiz_scores[quiz_id]['attempts'].append(score)
    
    return render_template('user/my_scores.html', quiz_scores=quiz_scores)


@user_bp.route('/score-detail/<int:score_id>')
@login_required
def score_detail(score_id):
    # Get the specific score record
    score = Score.query.get_or_404(score_id)
    
    # Ensure the score belongs to the current user
    if score.user_id != current_user.id and not current_user.is_admin:
        flash('You do not have permission to view this score.', 'danger')
        return redirect(url_for('user.my_scores'))
    
    # Get the quiz details
    quiz = Quiz.query.get(score.quiz_id)
    
    return render_template('user/score_detail.html', score=score, quiz=quiz)
