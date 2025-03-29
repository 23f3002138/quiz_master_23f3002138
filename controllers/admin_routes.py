from flask import render_template, request, redirect, url_for, flash, session
from models import db, User, Subject, Chapter, Quiz, Question, Score
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime, timedelta
from sqlalchemy import func, and_, case
import re
from . import admin_bp
from flask_login import login_required, current_user

def admin_required(func):
    @wraps(func)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please login to continue', 'error')
            return redirect(url_for('user.login', next=request.url))
        if not current_user.is_admin:
            flash('You do not have permission to access this page', 'error')
            return redirect(url_for('user.home'))
        return func(*args, **kwargs)
    return decorated_function

@admin_bp.route("/")
@login_required
def admin():
    if not current_user.is_admin:
        flash('Access denied. Admin privileges required.', 'error')
        return redirect(url_for('user.home'))
        
    # Get statistics
    total_users = User.query.filter_by(is_admin=False).count()
    total_subjects = Subject.query.count()
    total_chapters = Chapter.query.count()
    total_quizzes = Quiz.query.count()
    
    # Get recent activities
    recent_scores = Score.query.order_by(Score.timestamp.desc()).limit(5).all()
    recent_users = User.query.filter_by(is_admin=False).order_by(User.id.desc()).limit(5).all()
    
    # Get all subjects with their chapters for the tree view
    subjects = Subject.query.order_by(Subject.name).all()
    
    # For each subject, load its chapters
    for subject in subjects:
        subject.chapters = Chapter.query.filter_by(subject_id=subject.id).all()
    
    return render_template('admin.html',
                         total_users=total_users,
                         total_subjects=total_subjects,
                         total_chapters=total_chapters,
                         total_quizzes=total_quizzes,
                         recent_scores=recent_scores,
                         recent_users=recent_users,
                         subjects=subjects,
                         user=current_user)

@admin_bp.route("/subject/add")
@admin_required
def subject_add():
    return render_template('subject.html', user=current_user)

@admin_bp.route("/subject/add", methods=['POST'])
@admin_required
def subject_add_post():
    subject_name = request.form.get('name').strip()
    subject_description = request.form.get('description').strip()
    subject_status = request.form.get('status') == 'true'

    if not subject_name:
        flash("Please enter subject name", "error")
        return redirect(url_for('admin.subject_add'))

    if Subject.query.filter(Subject.name.ilike(subject_name)).first():
        flash('Subject already exists', 'error')
        return redirect(url_for('admin.subject_add'))

    if len(subject_name) > 64:
        flash("Subject name should not exceed 64 characters", "error")
        return redirect(url_for('admin.subject_add'))

    try:
        new_subject = Subject(
            name=subject_name,
            description=subject_description,
            status=subject_status
        )
        db.session.add(new_subject)
        db.session.commit()
        flash("Subject added successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding subject: {str(e)}", "error")
    
    return redirect(url_for('admin.admin'))

@admin_bp.route("/subject/<int:id>/edit")
@admin_required
def edit_subject(id):
    subject = Subject.query.get_or_404(id)
    return render_template('edit_subject.html', subject=subject, user=current_user)

@admin_bp.route("/subject/<int:id>/edit", methods=['POST'])
@admin_required
def edit_subject_post(id):
    subject = Subject.query.get_or_404(id)
    subject_name = request.form.get('name').strip()
    subject_description = request.form.get('description').strip()
    subject_status = request.form.get('status') == 'true'
    
    if not subject_name:
        flash("Please enter subject name", "error")
        return redirect(url_for('admin.edit_subject', id=id))

    # Check if another subject has the same name
    existing_subject = Subject.query.filter(
        and_(
            Subject.name.ilike(subject_name),
            Subject.id != id
        )
    ).first()
    
    if existing_subject:
        flash("Subject name already exists", "error")
        return redirect(url_for('admin.edit_subject', id=id))

    try:
        subject.name = subject_name
        subject.description = subject_description
        subject.status = subject_status
        db.session.commit()
        flash("Subject updated successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating subject: {str(e)}", "error")
    
    return redirect(url_for('admin.admin'))

@admin_bp.route("/subject/<int:id>/delete")
@admin_required
def delete_subject(id):
    subject = Subject.query.get_or_404(id)
    
    try:
        # Get all chapters and their quizzes
        chapters = Chapter.query.filter_by(subject_id=id).all()
        
        for chapter in chapters:
            # Delete all scores and questions for each quiz
            quizzes = Quiz.query.filter_by(chapter_id=chapter.id).all()
            for quiz in quizzes:
                Score.query.filter_by(quiz_id=quiz.id).delete()
                Question.query.filter_by(quiz_id=quiz.id).delete()
                db.session.delete(quiz)
            
            # Delete the chapter
            db.session.delete(chapter)
        
        # Finally delete the subject
        db.session.delete(subject)
        db.session.commit()
        flash("Subject and all associated data deleted successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting subject: {str(e)}", "error")
    
    return redirect(url_for('admin.admin'))

@admin_bp.route("/chapter/add")
@admin_required
def chapter_add():
    subject_id = request.args.get('subject_id', type=int)
    
    if not subject_id:
        flash("No subject selected", "error")
        return redirect(url_for('admin.admin'))
    
    subject = Subject.query.get_or_404(subject_id)
    return render_template('chapter.html', user=current_user, subject=subject)

@admin_bp.route("/chapter/add", methods=['POST'])
@admin_required
def chapter_add_post():
    chapter_name = request.form.get('name').strip()
    chapter_description = request.form.get('description').strip()
    chapter_difficulty = request.form.get('difficulty_level')
    subject_id = request.args.get('subject_id', type=int)
    
    if not subject_id:
        flash("No subject selected", "error")
        return redirect(url_for('admin.admin'))
    
    subject = Subject.query.get_or_404(subject_id)

    if not chapter_name:
        flash("Please enter chapter name", "error")
        return redirect(url_for('admin.chapter_add', subject_id=subject_id))

    if Chapter.query.filter(
        and_(
            Chapter.name.ilike(chapter_name),
            Chapter.subject_id == subject_id
        )
    ).first():
        flash('Chapter already exists in this subject', 'error')
        return redirect(url_for('admin.chapter_add', subject_id=subject_id))

    if len(chapter_name) > 64:
        flash("Chapter name should not exceed 64 characters", "error")
        return redirect(url_for('admin.chapter_add', subject_id=subject_id))

    try:
        new_chapter = Chapter(
            name=chapter_name,
            description=chapter_description,
            subject_id=subject.id,
            difficulty_level=chapter_difficulty
        )
        db.session.add(new_chapter)
        db.session.commit()
        flash("Chapter added successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error adding chapter: {str(e)}", "error")
    
    return redirect(url_for('admin.admin'))

@admin_bp.route("/chapter/<int:id>/edit")
@admin_required
def edit_chapter(id):
    chapter = Chapter.query.get_or_404(id)
    return render_template('edit_chapter.html', chapter=chapter, user=current_user)

@admin_bp.route("/chapter/<int:id>/edit", methods=['POST'])
@admin_required
def edit_chapter_post(id):
    chapter = Chapter.query.get_or_404(id)
    chapter_name = request.form.get('name').strip()
    chapter_description = request.form.get('description').strip()
    chapter_difficulty = request.form.get('difficulty_level')
    
    if not chapter_name:
        flash("Please enter chapter name", "error")
        return redirect(url_for('admin.edit_chapter', id=id))

    # Check if another chapter in the same subject has the same name
    existing_chapter = Chapter.query.filter(
        and_(
            Chapter.name.ilike(chapter_name),
            Chapter.subject_id == chapter.subject_id,
            Chapter.id != id
        )
    ).first()
    
    if existing_chapter:
        flash("Chapter name already exists in this subject", "error")
        return redirect(url_for('admin.edit_chapter', id=id))

    try:
        chapter.name = chapter_name
        chapter.description = chapter_description
        chapter.difficulty_level = chapter_difficulty
        db.session.commit()
        flash("Chapter updated successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating chapter: {str(e)}", "error")
    
    return redirect(url_for('admin.admin'))

@admin_bp.route("/chapter/<int:id>/delete")
@admin_required
def delete_chapter(id):
    chapter = Chapter.query.get_or_404(id)
    
    try:
        # Delete all scores and questions for each quiz
        quizzes = Quiz.query.filter_by(chapter_id=id).all()
        for quiz in quizzes:
            Score.query.filter_by(quiz_id=quiz.id).delete()
            Question.query.filter_by(quiz_id=quiz.id).delete()
            db.session.delete(quiz)
        
        # Delete the chapter
        db.session.delete(chapter)
        db.session.commit()
        flash("Chapter and all associated data deleted successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting chapter: {str(e)}", "error")
    
    return redirect(url_for('admin.admin'))

@admin_bp.route("/chapter/<int:chapter_id>/create")
@admin_required
def create_chapter(chapter_id):
    chapter = Chapter.query.get_or_404(chapter_id)
    return render_template('create_quiz.html', user=current_user, chapter=chapter)

@admin_bp.route("/chapter/<int:chapter_id>/create", methods=['POST'])
@admin_required
def create_chapter_post(chapter_id):
    chapter = Chapter.query.get_or_404(chapter_id)
    
    quiz_name = request.form.get('quiz_title').strip()
    no_of_question = request.form.get('no_of_question')
    marks = request.form.get('marks')
    date = request.form.get('date')
    time = request.form.get('time')
    remark = request.form.get('remark').strip()

    try:
        date = datetime.strptime(date, '%Y-%m-%d')
        time = int(time)
    except (ValueError, TypeError):
        flash("Invalid date or time format", "error")
        return redirect(url_for('admin.create_quiz', chapter_id=chapter_id))

    if not quiz_name:
        flash("Please enter quiz name", "error")
        return redirect(url_for('admin.create_quiz', chapter_id=chapter_id))

    if Quiz.query.filter(
        and_(
            Quiz.name.ilike(quiz_name),
            Quiz.chapter_id == chapter_id
        )
    ).first():
        flash('Quiz already exists in this chapter', 'error')
        return redirect(url_for('admin.create_quiz', chapter_id=chapter_id))

    # Validate numeric inputs
    try:
        no_of_question = int(no_of_question)
        marks = int(marks)
        time = int(time)
    except (ValueError, TypeError):
        flash("Invalid numeric input", "error")
        return redirect(url_for('admin.create_quiz', chapter_id=chapter_id))

    # Validate constraints
    if not (0 < no_of_question <= 100):
        flash("Number of questions must be between 1 and 100", "error")
        return redirect(url_for('admin.create_quiz', chapter_id=chapter_id))

    if not (0 < marks <= 100):
        flash("Marks must be between 1 and 100", "error")
        return redirect(url_for('admin.create_quiz', chapter_id=chapter_id))

    if not (0 < time <= 60):
        flash("Time must be between 1 and 60 minutes", "error")
        return redirect(url_for('admin.create_quiz', chapter_id=chapter_id))

    try:
        new_quiz = Quiz(
            name=quiz_name,
            no_of_question=no_of_question,
            marks=marks,
            date=date,
            time=time,
            remark=remark,
            chapter_id=chapter.id
        )
        db.session.add(new_quiz)
        db.session.commit()
        flash("Quiz created successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error creating quiz: {str(e)}", "error")
    
    return redirect(url_for('admin.admin'))

@admin_bp.route('/quiz')
@admin_required
def quiz_management():
    quizzes = Quiz.query.order_by(Quiz.date.desc()).all()
    chapters = Chapter.query.all()  # Assuming you have a Chapter model
    return render_template('quiz.html', quizzes=quizzes, chapters=chapters, user=current_user)

@admin_bp.route('/quiz/create', methods=['GET', 'POST'])
@admin_required
def create_quiz():
    chapters = Chapter.query.all()

    if request.method == 'POST':
        name = request.form['name']
        no_of_question = request.form['no_of_question']
        marks = request.form['marks']
        date_str = request.form['date']
        time_limit = request.form['time']  # This is the duration (e.g., minutes)
        remark = request.form['remark']
        chapter_id = request.form['chapter_id']

        # Convert date string to date object
        date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()

        # Ensure time limit is stored as an integer
        time_limit = int(time_limit)  # Convert from string to integer

        new_quiz = Quiz(
            name=name,
            no_of_question=no_of_question,
            marks=marks,
            date=date_obj,    # Proper date object
            time=time_limit,  # Now an integer (minutes)
            remark=remark,
            chapter_id=chapter_id
        )
        db.session.add(new_quiz)
        db.session.commit()

        flash('Quiz created successfully! Now, add questions.', 'success')
        return redirect(url_for('admin.add_questions', quiz_id=new_quiz.id))

    return render_template('create_quiz.html', chapters=chapters)

@admin_bp.route('/quiz/<int:quiz_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    chapters = Chapter.query.all()

    if request.method == 'POST':
        quiz.name = request.form['name']
        quiz.no_of_question = request.form['no_of_question']
        quiz.marks = request.form['marks']
        quiz.date = datetime.strptime(request.form['date'], "%Y-%m-%d").date()
        quiz.time = int(request.form['time'])  # Time as integer (minutes)
        quiz.remark = request.form['remark']
        quiz.chapter_id = request.form['chapter_id']

        db.session.commit()
        flash('Quiz updated successfully!', 'success')
        return redirect(url_for('admin.quiz_management'))

    return render_template('edit_quiz.html', quiz=quiz, chapters=chapters)


@admin_bp.route('/quiz/<int:quiz_id>/questions')
@admin_required
def view_questions(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    return render_template('questions.html', quiz=quiz)


@admin_bp.route('/question/<int:question_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_question(question_id):
    question = Question.query.get_or_404(question_id)

    if request.method == 'POST':
        question.question_name = request.form['question_name']
        question.option1 = request.form['option1']
        question.option2 = request.form['option2']
        question.option3 = request.form['option3']
        question.option4 = request.form['option4']
        question.correct_option = request.form['correct_option']

        db.session.commit()
        flash('Question updated successfully!', 'success')
        return redirect(url_for('admin.view_questions', quiz_id=question.quiz_id))

    return render_template('edit_question.html', question=question)


@admin_bp.route('/question/<int:question_id>/delete', methods=['POST'])
@admin_required
def delete_question(question_id):
    question = Question.query.get_or_404(question_id)
    quiz_id = question.quiz_id

    db.session.delete(question)
    db.session.commit()
    flash('Question deleted successfully!', 'success')

    return redirect(url_for('admin.view_questions', quiz_id=quiz_id))


@admin_bp.route('/quiz/<int:quiz_id>/add_questions', methods=['GET', 'POST'])
@admin_required
def add_questions(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    
    # Get current number of questions
    current_questions = Question.query.filter_by(quiz_id=quiz_id).count()
    
    if current_questions >= quiz.no_of_question:
        flash('All questions have been added successfully!', 'success')
        return redirect(url_for('admin.quiz_management'))

    if request.method == 'POST':
        question_name = request.form['question_name']
        option1 = request.form['option1']
        option2 = request.form['option2']
        option3 = request.form['option3']
        option4 = request.form['option4']
        correct_option = request.form['correct_option']
        
        # Create and add the question to the quiz
        new_question = Question(question_name=question_name, 
                                option1=option1, option2=option2, option3=option3, 
                                option4=option4, correct_option=correct_option, 
                                quiz_id=quiz.id)
        db.session.add(new_question)
        db.session.commit()
        
        # Check if we've reached the total number of questions
        current_questions = Question.query.filter_by(quiz_id=quiz_id).count()
        if current_questions >= quiz.no_of_question:
            flash('All questions have been added successfully!', 'success')
            return redirect(url_for('admin.quiz_management'))
        else:
            flash(f'Question added successfully! ({current_questions}/{quiz.no_of_question} questions)', 'success')
            return redirect(url_for('admin.add_questions', quiz_id=quiz.id))

    return render_template('add_questions.html', quiz=quiz, current_questions=current_questions)



@admin_bp.route('/quiz/<int:id>/delete')
@admin_required
def delete_quiz(id):
    quiz = Quiz.query.get_or_404(id)
    
    try:
        Score.query.filter_by(quiz_id=id).delete()
        Question.query.filter_by(quiz_id=id).delete()
        db.session.delete(quiz)
        db.session.commit()
        flash("Quiz and all associated data deleted successfully", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting quiz: {str(e)}", "error")
    
    return redirect(url_for('admin.quiz_management'))

@admin_bp.route('/quiz/<int:id>/show')
@admin_required
def show_quiz(id):
    quiz = Quiz.query.get_or_404(id)
    chapter = Chapter.query.get(quiz.chapter_id)
    subject = Subject.query.get(chapter.subject_id)
    return render_template('show_quiz_info.html', quiz=quiz, chapter=chapter, subject=subject, user=current_user)

@admin_bp.route('/quiz/<int:id>/edit', methods=['POST'])
@admin_required
def edit_quiz_post(id):
    quiz = Quiz.query.get_or_404(id)
    
    try:
        quiz.name = request.form.get('quiz_title').strip()
        quiz.no_of_question = int(request.form.get('no_of_question'))
        quiz.marks = int(request.form.get('marks'))
        quiz.date = datetime.strptime(request.form.get('date'), '%Y-%m-%d')
        quiz.time = int(request.form.get('time'))
        quiz.remark = request.form.get('remark').strip()
        
        # Validate constraints
        if not (0 < quiz.no_of_question <= 100):
            raise ValueError("Number of questions must be between 1 and 100")
        if not (0 < quiz.marks <= 100):
            raise ValueError("Marks must be between 1 and 100")
        if not (0 < quiz.time <= 60):
            raise ValueError("Time must be between 1 and 60 minutes")
            
        db.session.commit()
        flash('Quiz updated successfully', 'success')
    except ValueError as e:
        db.session.rollback()
        flash(f'Error updating quiz: {str(e)}', 'error')
    except Exception as e:
        db.session.rollback()
        flash(f'Error updating quiz: {str(e)}', 'error')
    
    return redirect(url_for('admin.quiz_management'))

@admin_bp.route('/quiz/<int:id>/add_question')
@admin_required
def add_question(id):
    quiz = Quiz.query.get_or_404(id)
    return render_template('question.html', quiz=quiz, user=current_user)

@admin_bp.route('/quiz/<int:id>/add_question', methods=['POST'])
@admin_required
def add_question_post(id):
    quiz = Quiz.query.get_or_404(id)
    
    question = request.form.get('question_name').strip()
    option1 = request.form.get('option1').strip()
    option2 = request.form.get('option2').strip()
    option3 = request.form.get('option3').strip()
    option4 = request.form.get('option4').strip()
    correct_option = request.form.get('correct_option')

    if not all([question, option1, option2, option3, option4, correct_option]):
        flash('Please fill all fields', 'error')
        return redirect(url_for('admin.add_question', id=id))

    try:
        new_question = Question(
            question_name=question,
            option1=option1,
            option2=option2,
            option3=option3,
            option4=option4,
            correct_option=correct_option,
            quiz_id=id
        )
        db.session.add(new_question)
        db.session.commit()
        flash('Question added successfully', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error adding question: {str(e)}', 'error')
    
    return redirect(url_for('admin.quiz_management'))

@admin_bp.route('/summary')
@admin_required
def summary():
    # Subject-wise statistics (keep existing code)
    subject_top_scores = db.session.query(
        Subject.name.label('subject_name'),
        func.max(Score.marks / Quiz.marks * 100).label('top_score')
    ).join(
        Quiz, Quiz.id == Score.quiz_id
    ).join(
        Chapter, Chapter.id == Quiz.chapter_id 
    ).join(
        Subject, Subject.id == Chapter.subject_id  
    ).group_by(Subject.name).all()
    
    subject_attempts = db.session.query(
        Subject.name.label('subject_name'),
        func.count(Score.id).label('attempts')
    ).join(
        Quiz, Quiz.id == Score.quiz_id
    ).join(
        Chapter, Chapter.id == Quiz.chapter_id 
    ).join(
        Subject, Subject.id == Chapter.subject_id  
    ).group_by(Subject.name).all()
    
    subject_avg_scores = db.session.query(
        Subject.name.label('subject_name'),
        func.avg(Score.marks / Quiz.marks * 100).label('avg_score')
    ).join(
        Quiz, Quiz.id == Score.quiz_id
    ).join(
        Chapter, Chapter.id == Quiz.chapter_id 
    ).join(
        Subject, Subject.id == Chapter.subject_id  
    ).group_by(Subject.name).all()
    
    labels = [score.subject_name for score in subject_top_scores]
    top_scores = [score.top_score for score in subject_top_scores]
    attempts = [attempt.attempts for attempt in subject_attempts]
    avg_scores = [round(score.avg_score, 2) for score in subject_avg_scores]
    
    # New summary statistics
    user_count = User.query.filter_by(is_admin=False).count()
    quiz_count = Quiz.query.count()
    attempt_count = Score.query.count()
    
    # Calculate overall average score
    avg_score_query = db.session.query(func.avg(Score.marks / Quiz.marks * 100)).join(
        Quiz, Quiz.id == Score.quiz_id
    ).scalar()
    avg_score = round(avg_score_query, 1) if avg_score_query else 0
    
    # Top performing students
    top_students_query = db.session.query(
        User.id,
        User.username,
        func.count(Score.id).label('quiz_count'),
        func.avg(Score.marks / Quiz.marks * 100).label('avg_score'),
        func.max(Score.marks / Quiz.marks * 100).label('best_score')
    ).join(
        Score, Score.user_id == User.id
    ).join(
        Quiz, Quiz.id == Score.quiz_id
    ).filter(
        User.is_admin == False
    ).group_by(
        User.id
    ).order_by(
        func.avg(Score.marks / Quiz.marks * 100).desc()
    ).limit(5).all()
    
    top_students = [
        {
            'username': student.username,
            'quiz_count': student.quiz_count,
            'avg_score': round(student.avg_score, 1),
            'best_score': round(student.best_score, 1)
        } for student in top_students_query
    ]
    
    # Most popular quizzes - FIX THE CASE STATEMENT HERE
    popular_quizzes_query = db.session.query(
        Quiz.id,
        Quiz.name,
        Subject.name.label('subject_name'),
        Chapter.name.label('chapter_name'),
        func.count(Score.id).label('attempt_count'),
        func.avg(Score.marks / Quiz.marks * 100).label('avg_score'),
        # Updated case syntax - pass whens as individual arguments, not as a list
        func.sum(case(
            (Score.marks / Quiz.marks >= 0.7, 1),
            else_=0
        )).label('passes'),
        func.count(Score.id).label('total')
    ).join(
        Score, Score.quiz_id == Quiz.id
    ).join(
        Chapter, Chapter.id == Quiz.chapter_id
    ).join(
        Subject, Subject.id == Chapter.subject_id
    ).group_by(
        Quiz.id, Quiz.name, Subject.name, Chapter.name
    ).order_by(
        func.count(Score.id).desc()
    ).limit(5).all()
    
    popular_quizzes = [
        {
            'name': quiz.name,
            'subject': quiz.subject_name,
            'chapter': quiz.chapter_name,
            'attempts': quiz.attempt_count,
            'avg_score': round(quiz.avg_score, 1),
            'pass_rate': round((quiz.passes / quiz.total) * 100, 1) if quiz.total > 0 else 0
        } for quiz in popular_quizzes_query
    ]
    
    return render_template('summary.html',
                         user=current_user,
                         labels=labels,
                         top_scores=top_scores,
                         attempts=attempts,
                         avg_scores=avg_scores,
                         user_count=user_count,
                         quiz_count=quiz_count,
                         attempt_count=attempt_count,
                         avg_score=avg_score,
                         top_students=top_students,
                         popular_quizzes=popular_quizzes)

@admin_bp.route('/user_data')
@admin_required
def user_data():
    users = User.query.filter(User.is_admin.is_(False)).order_by(User.username).all()
    return render_template('user_data.html', users=users, user=current_user)

@admin_bp.route('/user/<int:id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_user(id):
    user_to_delete = User.query.get_or_404(id)
    
    if user_to_delete.id == current_user.id:
        flash('Cannot delete your own account!', 'error')
        return redirect(url_for('admin.admin'))
    
    try:
        # Delete all scores for this user
        Score.query.filter_by(user_id=id).delete()
        # Delete the user
        db.session.delete(user_to_delete)
        db.session.commit()
        flash('User and all associated data deleted successfully', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting user: {str(e)}', 'error')

    return redirect(url_for('admin.admin'))
