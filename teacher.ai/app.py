from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify

from pymongo import MongoClient
from flask_bcrypt import Bcrypt
import google.generativeai as genai

from flask import Flask, redirect, url_for, session
from authlib.integrations.flask_client import OAuth

import os
app = Flask(__name__)

# MongoDB setup
client = MongoClient('mongodb://localhost:27017/')
db = client['your_platform']
users = db['users']

app.secret_key = 'AIzaSyA71oSJYYdvO2WMAkYLylcSZ2mg_KNLRVc'
bcrypt = Bcrypt(app)
genai.configure(api_key='AIzaSyA71oSJYYdvO2WMAkYLylcSZ2mg_KNLRVc')


model = genai.GenerativeModel("gemini-2.5-flash-lite")
chat = model.start_chat()

# OAuth setup
oauth = OAuth(app)
google = oauth.register(
    name='google',
    client_id='806224029441-3c5ocrch167p8fl42fo3797eas667dfb.apps.googleusercontent.com',
    client_secret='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',
    access_token_url='https://accounts.google.com/o/oauth2/token',
    access_token_params=None,
    authorize_url='https://accounts.google.com/o/oauth2/auth',
    authorize_params=None,
    api_base_url='https://www.googleapis.com/oauth2/v1/',
    userinfo_endpoint='https://www.googleapis.com/oauth2/v1/userinfo',
    client_kwargs={'scope': 'openid email profile'},
)

# Routes
@app.route('/')
def home():
    return redirect(url_for('signup'))


@app.route('/auth/google')
def login_google():
    redirect_uri = url_for('google_auth_callback', _external=True)
    return google.authorize_redirect(redirect_uri)

@app.route('/auth/google/callback')
def google_auth_callback():
    token = google.authorize_access_token()
    resp = google.get('userinfo')
    user_info = resp.json()

    user_email = user_info.get('email', '')
    if not user_email.endswith('@marian.org'):
        flash("❌ Only @marian.org email addresses are allowed.")
        return redirect(url_for('signup'))


    # Save or update user in MongoDB
    user = {
        "name": user_info.get("name", ""),
        "email": user_email,
        "profile_pic": user_info.get("picture", ""),
        "oauth_provider": "google"
    }

    users.update_one({'email': user_email}, {'$set': user}, upsert=True)

    # Set session
    session['user'] = user

    return redirect(url_for('dashboard'))

@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        flash("Please sign in first.")
        return redirect(url_for('signup'))

    user = session.get('user', {})
    # Normalize user fields for the template: ensure `first_name` exists where possible
    first_name = user.get('first_name')
    if not first_name:
        # Try to extract first name from OAuth `name` field
        full_name = user.get('name', '')
        if full_name:
            first_name = full_name.split()[0]
    # Fallback to email if no name available
    if not first_name:
        first_name = user.get('email', '')

    template_user = {
        'first_name': first_name,
        'last_name': user.get('last_name', ''),
        'email': user.get('email', ''),
        'profile_pic': user.get('profile_pic', '')
    }

    return render_template('dashboard.html', user=template_user)

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.")
    return redirect(url_for('signup'))


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        first_name = request.form['firstName']
        last_name = request.form['lastName']
        email = request.form['email']
        password = request.form['password']

        if users.find_one({'email': email}):
            flash('Email already exists.')
            return redirect(url_for('signup'))

        hashed_pw = bcrypt.generate_password_hash(password).decode('utf-8')
        users.insert_one({
            'first_name': first_name,
            'last_name': last_name,
            'email': email,
            'password': hashed_pw
        })

        flash('Signup successful. Please log in.')
        return redirect(url_for('login'))

    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password_input = request.form['password']

        user = users.find_one({'email': email})
        if user and bcrypt.check_password_hash(user['password'], password_input):
            session['user'] = {
                'email': user['email'],
                'first_name': user['first_name'],
                'last_name': user['last_name']
            }
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password')
            return redirect(url_for('login'))

    return render_template('login.html')


@app.route('/generate_plan', methods=['POST'])
def generate_plan():
    data = request.get_json()
    plan_type = data.get('type')
    
    # Define prompts for each type
    prompts = {
        "instructional": """Act as an expert in Outcome-Based Education (OBE) and instructional design. Your role is to assist in developing a course plan by breaking down high-level course outcomes into granular, measurable micro-outcomes.

You will be provided with:
• A Course Outcome (CO)
• A corresponding Learning Module or Topic

Your task is to:
1. Divide the learning module into smaller logical subtopics.
2. For each subtopic, identify a micro-outcome that:
   - Is clearly linked to the subtopic
   - Contributes directly to the attainment of the parent Course Outcome
   - Aligns with the Bloom's Taxonomy level of the parent CO or lower
3. For each micro-outcome and its corresponding topic:
   - Suggest dynamic, interactive, and appropriate teaching–learning activities
   - Recommend tools or platforms that can support the learning environment
   - Propose formative assessment techniques or performance indicators that can be used to evaluate the achievement of the micro-outcome
   - Indicate the Bloom's cognitive level addressed
   - Allocate a time span not exceeding 3 hours per micro-outcome

Design Considerations:
• All micro-outcomes together should fully support the attainment of the parent Course Outcome
• Ensure logical progression and Bloom's alignment
• Promote active learning and constructive alignment between content, pedagogy, and assessment

Output Format:
Present your response as a clean HTML table with simple, professional styling using the following structure:
html
<div style="overflow-x: auto; margin: 20px 0;">
<table style="width: 100%; border-collapse: collapse; font-family: Arial, sans-serif; border: 1px solid #333;">
<thead>
<tr style="background-color: #f5f5f5; border-bottom: 2px solid #333;">
<th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Micro Outcome Code</th>
<th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Micro Outcome</th>
<th style="padding: 12px 8px; text-align: center; font-weight: bold; border: 1px solid #333;">Time (Hours)</th>
<th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Content/Topic</th>
<th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Teaching–Learning Activity</th>
<th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Tools & Support Systems</th>
<th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Formative Assessment Indicators</th>
<th style="padding: 12px 8px; text-align: center; font-weight: bold; border: 1px solid #333;">Bloom's Taxonomy Level</th>
</tr>
</thead>
<tbody>
[TABLE ROWS HERE]
</tbody>
</table>
</div>


Use CO1.1, CO1.2, CO1.3... as the micro-outcome codes, where CO is the identifier of the parent course outcome.

The Course Outcome and Learning Module will be provided next. Wait for input before generating the output.""",

        "combined": """Act as an expert in Outcome-Based Education (OBE) and instructional design. Your role is to assist in developing a COMBINED course plan by breaking down multiple high-level course outcomes into granular, measurable micro-outcomes in a SINGLE comprehensive table.

You will be provided with:
• Multiple Course Outcomes (CO1, CO2, CO3, etc.)
• Their corresponding Learning Modules or Topics
• Time durations for each course

Your task is to:
1. For each course, divide the learning module into smaller logical subtopics.
2. For each subtopic, identify a micro-outcome that:
   - Is clearly linked to the subtopic
   - Contributes directly to the attainment of the parent Course Outcome
   - Aligns with the Bloom's Taxonomy level of the parent CO or lower
3. For each micro-outcome and its corresponding topic:
   - Suggest dynamic, interactive, and appropriate teaching–learning activities
   - Recommend tools or platforms that can support the learning environment
   - Propose formative assessment techniques or performance indicators
   - Indicate the Bloom's cognitive level addressed
   - Allocate appropriate time spans based on the total duration provided

IMPORTANT: Generate ONE SINGLE TABLE that combines all courses. Do not create separate tables for each course.

Design Considerations:
• All micro-outcomes together should fully support the attainment of their respective parent Course Outcomes
• Ensure logical progression and Bloom's alignment within each course
• Promote active learning and constructive alignment between content, pedagogy, and assessment
• Maintain clear distinction between different courses using the coding system

I would like to add two brief textual sections to the course plan:

Pre-requisites for doing the course
Generate a concise and humanized text (maximum 50 words) describing the basic knowledge and skills a student should ideally have before taking this course. It must be strictly aligned with the course content and level (foundation/intermediate/advanced). Avoid generic statements. Place this text under the subtitle “Pre-requisites for doing the course”.

Course Description
Generate a very brief (maximum 100 words) yet meaningful and humanized summary of the course. The text should clearly reflect the course’s academic purpose, what students will learn, and its broader relevance or applications. Keep it specific to the course plan and avoid abstract phrases. Display this text under the subtitle “Course Description".
Please generate three additional descriptive sections to be included immediately after the tabular Course Blueprint in the course plan. These sections must be entirely based on the teaching-learning activities and formative assessments listed in the blueprint table. Any updates in the course blueprint must be reflected accordingly in these sections.
________________________________________
1.	Course Delivery Methods
Under the subtitle “Course Delivery Methods,” provide a well-structured paragraph summarizing the key teaching-learning methods used in the course. Each method mentioned should correspond to those in the blueprint (e.g., simulations, timeline creation, guided reading, spreadsheet tasks). Present each method as a named activity along with the type of learning experience it delivers (e.g., experiential, reflective, collaborative, inquiry-based). The paragraph should be written in a humanized tone and remain consistent with the course level and subject domain. Give each delivery method in bullet points.
2.	Formative Assessments
Under the subtitle “Formative Assessments,” generate a short paragraph describing the range of formative evaluation techniques used in the course. Highlight the types of assessments (e.g., quizzes, concept maps, role plays, rubrics, reflective notes) and the learning purposes they serve (e.g., checking understanding, application of concepts, peer feedback, skill demonstration). The explanation should align precisely with the assessment tools used in the course blueprint and reflect the diversity of feedback and evaluation strategies adopted throughout the course. Give each formative assessment method in bullet points.
3.	
4.	Cross-Cutting Issues
Under the subtitle “Cross-Cutting Issues,” produce a paragraph identifying and explaining how the course integrates relevant societal themes such as:
•	Gender Equity
•	Sustainability
•	Entrepreneurial Initiatives
•	Social Accountability
Specify which cross-cutting issue(s) are addressed and clearly describe the topic(s) or activity(ies) in the blueprint where these issues are embedded. The paragraph should be brief, specific, and directly traceable to the course design table. Give each activity in cross cutting issues in separate bullet points
Ensure all three sections are written in a professional, engaging, and humanized tone, fully aligned with the blueprint, and provide clarity for faculty reviewers and learners alike.



Output Format:
Present your response as a clean HTML table with simple, professional styling using the following structure:

<!-- Course Info Section (Two Columns Aligned) -->
<div style="display: flex; justify-content: space-between; flex-wrap: wrap; margin-bottom: 32px; font-family: Arial, sans-serif; color: #1f2937;">
  <div style="flex: 1; min-width: 250px;">
    <p><strong>Course Code:</strong> [Course Code]</p>
    <p><strong>Course Name:</strong> [Course Name]</p>
    <p><strong>Credits:</strong> [Credits]</p>
    <p><strong>Program:</strong> [Program]</p>
  </div>
  <div style="flex: 1; min-width: 250px;">
    <p><strong>Academic Level:</strong> [Academic Level]</p>
    <p><strong>Teacher's Name:</strong> [Teacher's Name]</p>
    <p><strong>Total Hours:</strong> [Total Hours]</p>
  </div>
</div>


<b>Course Description</b>  
<p style="margin-bottom: 16px;">
Generate a concise (max 100 words), humanized summary of the course. It should highlight the course scope, what students will learn, and its academic and real-world relevance.
</p>

<b>Pre-requisites for Doing the Course</b>  
<p style="margin-bottom: 16px;">
Generate a short (max 50 words), humanized paragraph about the basic skills or knowledge required to take this course. It should align with the course level and be specific to the domain.
</p>

<div style="margin-bottom: 24px;">
  <h3>Course Outcomes</h3>
  <ul style="margin-top: 8px; margin-left: 20px; line-height: 1.6; list-style-type: none; padding-left: 0;">
    {% for co_number, outcome in course_outcomes.items() %}
      <li><b>CO{{ loop.index }}:</b> {{ outcome }}</li>
    {% endfor %}
  </ul>
</div>
Under the subtitle “Course Outcomes”, list all the course outcomes exactly as received in the input.  
Each outcome must be prefixed with a code in the format: CO1:, CO2:, CO3:, etc.  
Each outcome should appear on a new line.  

⚠️ Important:  
• **Do not change** the structure, wording, phrasing, or punctuation of any course outcome.  
• **Preserve the exact input text** without summarizing, rephrasing, or reordering.
</ul>
</div>

You will receive a list of Course Outcomes (COs) and their corresponding topic inputs. 

<div style="margin-bottom: 24px;">
  <h3>Syllabus</h3>
  <ul style="margin-left: 20px; line-height: 1.6; list-style-type: none; padding-left: 0;">
    {% for module_number, topic in manual_input_topics.items() %}
      <li><b>Module {{ loop.index }}:</b><br>{{ topic | safe }}</li>
    {% endfor %}
  </ul>
</div>
Your task is as follows:

1. Under the heading **Course Outcomes**, list each CO exactly as received, with the format:
   - CO1: [Exact text of course outcome 1]
   - CO2: [Exact text of course outcome 2]
   - CO3: [and so on...]

2. Under the heading **Syllabus**, list the manually entered topics for each Course Outcome. 
   Each Course Outcome's topics must be presented as a separate module:
   - Module 1: [Topics entered by user for CO1]
   - Module 2: [Topics entered by user for CO2]
   - Module 3: [Topics entered by user for CO3]
   - (continue for all provided COs)

⚠️ Critical Rules:
• Use only the **manually entered topics** for the Syllabus section — do **not** generate or alter content using AI.
• Do **not** rephrase, reword, or format the topic inputs. Preserve punctuation, order, and structure exactly as entered.
• Each module should reflect the topics **as grouped by the user’s input corresponding to a CO**.
• Do not include or infer any content from the course outcome while listing the topics.

Your response should follow this structure exactly.

<b>Course Design Table</b>  
<div style="overflow-x: auto; margin: 20px 0;">
<table style="width: 100%; border-collapse: collapse; font-family: Arial, sans-serif; border: 1px solid #333;">
<thead>
<tr style="background-color: #f5f5f5; border-bottom: 2px solid #333;">
  <th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Micro Outcome Code</th>
  <th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Micro Outcome</th>
  <th style="padding: 12px 8px; text-align: center; font-weight: bold; border: 1px solid #333;">Time (Hours)</th>
  <th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Content/Topic</th>
  <th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Teaching–Learning Activity</th>
  <th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Tools & Support Systems</th>
  <th style="padding: 12px 8px; text-align: left; font-weight: bold; border: 1px solid #333;">Formative Assessment Indicators</th>
  <th style="padding: 12px 8px; text-align: center; font-weight: bold; border: 1px solid #333;">Bloom's Taxonomy Level</th>
</tr>
</thead>
<tbody>
<!-- Sample Row - Add more as needed -->
<tr>
  <td style="padding: 12px 8px; text-align: left; border: 1px solid #333;">CO1.1</td>
  <td style="padding: 12px 8px; text-align: left; border: 1px solid #333;">Understand key principles of monetary policy</td>
  <td style="padding: 12px 8px; text-align: center; border: 1px solid #333;">2</td>
  <td style="padding: 12px 8px; text-align: left; border: 1px solid #333;">Monetary Policy in India</td>
  <td style="padding: 12px 8px; text-align: left; border: 1px solid #333;">Lecture and Group Discussion</td>
  <td style="padding: 12px 8px; text-align: left; border: 1px solid #333;">Presentation, Whiteboard</td>
  <td style="padding: 12px 8px; text-align: left; border: 1px solid #333;">Quiz</td>
  <td style="padding: 12px 8px; text-align: center; border: 1px solid #333;">Apply</td>
</tr>
</tbody>
</table>
</div>

<b>Course Delivery Methods</b>  
<ul style="margin-bottom: 16px;">
  <li><b>Lecture:</b> Traditional instructor-led learning focusing on core concepts and theories.</li>
  <li><b>Group Discussions:</b> Interactive sessions that foster collaborative learning and idea sharing.</li>
  <li><b>Case Studies:</b> Real-world applications of concepts to develop problem-solving skills.</li>
</ul>

<b>Formative Assessments</b>  
<ul style="margin-bottom: 16px;">
  <li><b>Quiz:</b> A short, timed assessment to test understanding of key concepts.</li>
  <li><b>Reflective Journals:</b> A tool for students to record their thoughts and track learning progress.</li>
  <li><b>Peer Feedback:</b> Evaluation of fellow students’ work to promote collaborative improvement.</li>
</ul>

<b>Cross-Cutting Issues</b>  
<ul style="margin-bottom: 16px;">
  <li><b>Gender Equity:</b> Addressed through case studies highlighting gender issues in banking and finance.</li>
  <li><b>Sustainability:</b> Integration of sustainable practices in banking systems as part of the course discussion.</li>
  <li><b>Entrepreneurial Initiatives:</b> Encouraging entrepreneurial thinking through real-world banking startup case studies.</li>
</ul>

"""   }

    try:
        response = chat.send_message(prompts[plan_type])
        return jsonify({"response": response.text})
    except Exception as e:
        return jsonify({"error": str(e)}), 500



def extract_course_description(message):
    lines = message.strip().split('\n')
    desc = ""
    for i, line in enumerate(lines):
        if "Course Description" in line:
            for j in range(i + 1, len(lines)):
                if lines[j].strip():
                    desc = lines[j].strip()
                    break
            break
    if desc:
        return f'''
        <div style="margin-bottom: 20px;">
            <h3 style="margin-bottom: 6px; color: #1f2937;">Course Description</h3>
            <p style="margin: 0; font-size: 15px; color: #374151;">{desc}</p>
        </div>
        '''
    return ""


def extract_course_prerequisites(message):
    lines = message.strip().split('\n')
    pre = ""
    for i, line in enumerate(lines):
        if "Pre-requisites for doing the course" in line:
            for j in range(i + 1, len(lines)):
                if lines[j].strip():
                    pre = lines[j].strip()
                    break
            break
    if pre:
        return f'''
        <div style="margin-bottom: 20px;">
            <h3 style="margin-bottom: 6px; color: #1f2937;">Pre-requisites for doing the course</h3>
            <p style="margin: 0; font-size: 15px; color: #374151;">{pre}</p>
        </div>
        '''
    return ""

def extract_course_info(message):
    """Extract and format course information from the message to match the layout"""
    lines = message.strip().split('\n')
    course_info_html = ""

    course_code = None
    academic_level = None
    course_name = None
    teacher_name = None
    credits = None
    total_hours = None
    program = None

    for line in lines:
        line = line.strip()
        if line.startswith('Course Code:'):
            course_code = line.replace('Course Code:', '').strip()
        elif line.startswith('Academic Level:'):
            academic_level = line.replace('Academic Level:', '').strip()
        elif line.startswith('Course Name:'):
            course_name = line.replace('Course Name:', '').strip()
        elif line.startswith('Teacher Name:') or line.startswith("Teacher's Name:"):
            teacher_name = line.replace('Teacher Name:', '').replace("Teacher's Name:", '').strip()
        elif line.startswith('Credits:'):
            credits = line.replace('Credits:', '').strip()
        elif line.startswith('Total Hours:'):
            total_hours = line.replace('Total Hours:', '').strip()
        elif line.startswith('Program:'):
            program = line.replace('Program:', '').strip()

    if any([course_code, academic_level, course_name, teacher_name, credits, total_hours, program]):
        course_info_html = f'''
        <div class="course-info-display" style="margin-bottom: 30px;">
            <div style="display: flex; flex-wrap: wrap; gap: 20px 40px; margin-bottom: 10px;">
                <div style="flex: 1 0 200px;">
                    <span style="font-weight: bold;">Course Code:</span> {course_code or ''}
                </div>
                <div style="flex: 1 0 200px;">
                    <span style="font-weight: bold;">Academic Level:</span> {academic_level or ''}
                </div>
            </div>
            <div style="display: flex; flex-wrap: wrap; gap: 20px 40px; margin-bottom: 10px;">
                <div style="flex: 1 0 200px;">
                    <span style="font-weight: bold;">Course Name:</span> {course_name or ''}
                </div>
                <div style="flex: 1 0 200px;">
                    <span style="font-weight: bold;">Teacher's Name:</span> {teacher_name or ''}
                </div>
            </div>
            <div style="display: flex; flex-wrap: wrap; gap: 20px 40px; margin-bottom: 10px;">
                <div style="flex: 1 0 200px;">
                    <span style="font-weight: bold;">Credits:</span> {credits or ''}
                </div>
                <div style="flex: 1 0 200px;">
                    <span style="font-weight: bold;">Total Hours:</span> {total_hours or ''}
                </div>
            </div>
            <div style="display: flex; flex-wrap: wrap; gap: 20px 40px;">
                <div style="flex: 1 0 200px;">
                    <span style="font-weight: bold;">Program:</span> {program or ''}
                </div>
            </div>
        </div>
        '''

    return course_info_html

def render_assessment_matrix(matrix, num_cos):
    if not matrix or not num_cos:
        return ''
    
    headers = ['Component', 'Weightage'] + [f'CO{i+1}' for i in range(num_cos)]
    html = '<div style="margin-top: 24px;"><h3 style="color:#1f2937;">Assessment Matrix</h3>'
    html += '<table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse; width: 100%;">'
    html += '<tr>' + ''.join(f'<th>{h}</th>' for h in headers) + '</tr>'

    for row in matrix:
        html += '<tr>'
        html += f'<td>{row["component"]}</td>'
        html += f'<td>{row["weightage"]}</td>'
        html += ''.join('<td>✓</td>' if checked else '<td></td>' for checked in row['co_map'])
        html += '</tr>'

    html += '</table></div>'
    return html


def extract_course_policies(message):
    lines = message.strip().split('\n')
    policy_lines = []
    capturing = False

    for line in lines:
        if "Policies:" in line:
            capturing = True
            # Get everything after "Policies:" and treat it as a first paragraph line
            first_line = line.split("Policies:", 1)[1].strip()
            if first_line:
                policy_lines.append(first_line)
            continue
        if capturing:
            if line.strip() == "":
                break
            policy_lines.append(line.strip())

    if not policy_lines:
        return ""

    formatted_lines = []
    inside_list = False
    first_non_bullet = True

    for line in policy_lines:
        if line.startswith("•"):
            if not inside_list:
                formatted_lines.append("<ul>")
                inside_list = True
            formatted_lines.append(f"<li>{line[1:].strip()}</li>")
        else:
            if inside_list:
                formatted_lines.append("</ul>")
                inside_list = False
            if first_non_bullet:
                formatted_lines.append(f"<p><strong>{line}</strong></p>")
                first_non_bullet = False
            else:
                # Auto-bold subheading-like lines ending with colon
                if line.endswith(':') and len(line.split()) <= 10:
                    formatted_lines.append(f"<p><strong>{line}</strong></p>")
                else:
                    formatted_lines.append(f"<p>{line}</p>")

    if inside_list:
        formatted_lines.append("</ul>")

    policy_html = "\n".join(formatted_lines)

    return f'''
    <div style="margin-top: 24px; margin-bottom: 20px;">
        <h3 style="margin-bottom: 6px; color: #1f2937;">Course Policies</h3>
        <div style="font-size: 15px; color: #374151;">{policy_html}</div>
    </div>
    '''



def extract_course_outcomes(message):
    """Extract and format course outcomes and topics from the message"""
    lines = message.strip().split('\n')
    cos_html = ""
    topics_html = ""

    if 'Combined Course Plan:' in message:
        # Handle combined course plan
        cos_html = '<div class="cos-container"><div class="cos-title"><strong>Course Outcomes (COs)</strong></div>'
        topics_html = '<div class="topics-container"><div class="topics-title"><strong>Syllabus</strong></div>'

        current_course = None
        current_co = None
        current_topic = None
        current_duration = None
        course_counter = 1

        for line in lines:
            line = line.strip()
            if line.startswith('Course ') and line.endswith(':'):
                if current_course is not None and current_co and current_topic and current_duration:
                    cos_html += f'''
                    <div class="co-item">
                        <div class="co-content"><strong>CO{course_counter - 1}:</strong> {current_co}</div>
                    </div>
                    '''
                    topics_html += f'''
                    <div class="topic-item">
                        <div class="topic-label">Module {course_counter - 1}</div>
                        <div class="topic-content">{current_topic}</div>
                    </div>
                    '''
                current_course = line.replace(':', '')
                current_co = None
                current_topic = None
                current_duration = None

            elif line.startswith('Course Outcome:'):
                current_co = line.replace('Course Outcome:', '').strip()
            elif line.startswith('Topic:'):
                current_topic = line.replace('Topic:', '').strip()
            elif line.startswith('Time Duration:'):
                current_duration = line.replace('Time Duration:', '').strip()
                if current_co and current_topic and current_duration:
                    cos_html += f'''
                    <div class="co-item">
                        <div class="co-content"><strong>CO{course_counter}:</strong> {current_co}</div>
                    </div>
                    '''
                    topics_html += f'''
                    <div class="topic-item">
                        <div class="topic-label">Module {course_counter}</div>
                        <div class="topic-content">{current_topic}</div>
                    </div>
                    '''
                    course_counter += 1
                    current_co = None
                    current_topic = None
                    current_duration = None

        cos_html += '</div>'
        topics_html += '</div>'

    else:
        # Handle single course plan
        co = None
        topic = None
        duration = None

        for line in lines:
            line = line.strip()
            if line.startswith('Course Outcome:'):
                co = line.replace('Course Outcome:', '').strip()
            elif line.startswith('Topic:'):
                topic = line.replace('Topic:', '').strip()
            elif line.startswith('Time Duration:'):
                duration = line.replace('Time Duration:', '').strip()

        if co and topic and duration:
            cos_html = f'''
            <div class="cos-container">
                <div class="cos-title">Course Outcome (CO)</div>
                <div class="co-item">
                    <div class="co-label">CO1</div>
                    <div class="co-content"><strong>Course Outcome:</strong> {co}</div>
                </div>
            </div>
            '''
            topics_html = f'''
            <div class="topics-container">
                <div class="topics-title">Learning Topic</div>
                <div class="topic-item">
                    <div class="topic-label">Module 1</div>
                    <div class="topic-content">{topic}</div>
                </div>
            </div>
            '''

    return cos_html + topics_html

@app.route('/assessment-builder')
def assessment_builder():
    return render_template('assessment_builder.html')

@app.route('/save-assessment-data', methods=['POST'])
def save_assessment_data():
    data = request.get_json()
    session['assessment_matrix'] = data['matrix']
    session['num_cos'] = data['numCOs']
    return '', 204  # success, no content


@app.route('/continue_chat', methods=['POST'])
def continue_chat():
    data = request.get_json()
    message = data.get('message')
    include_policies = data.get('includePolicies', False)
    include_assessment = data.get('includeAssessment', False)  # ✅ ADD THIS
    plan_type = data.get('type', 'instructional')
    show_policies = plan_type.lower() == 'combined'
    assessment_matrix = session.get('assessment_matrix')
    num_cos = session.get('num_cos')

    try:
        response = chat.send_message(message)

        cleaned_response = response.text.replace('```html', '').replace('```', '').strip()

        course_desc_section = extract_course_description(message)
        prereq_section = extract_course_prerequisites(message)
        cos_and_topics_section = extract_course_outcomes(message)

        final_response = f"""
<div style="margin: 20px 0; font-family: Arial, sans-serif; line-height: 1.5;">
    <div style="white-space: normal; font-size: 15px; line-height: 1.5;">
        {cleaned_response}
    </div>
    {render_assessment_matrix(assessment_matrix, num_cos) if include_assessment else ''}
    {extract_course_policies(message) if show_policies else ''}
</div>
"""


        return jsonify({"response": final_response})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Include your extract_course_info and extract_course_outcomes functions here
# (You already have them correctly defined in your original code — no changes required)

if __name__ == '__main__':
    app.run(debug=True)