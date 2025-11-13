###### Packages Used ######
import streamlit as st
import pandas as pd
import base64
import random
import time
import datetime
import pymysql
import os
import socket
import platform
import geocoder
import secrets
import io
import re
import math
from geopy.geocoders import Nominatim
from pyresparser import ResumeParser
from pdfminer3.layout import LAParams
from pdfminer3.pdfpage import PDFPage
from pdfminer3.pdfinterp import PDFResourceManager, PDFPageInterpreter
from pdfminer3.converter import TextConverter
from streamlit_tags import st_tags
from PIL import Image

# pre stored data for prediction purposes
try:
    from Courses import ds_course, web_course, android_course, ios_course, uiux_course, resume_videos, interview_videos
except ImportError:
    st.error("Could not find Courses.py. Please ensure it's in the same directory.")
    # Dummy data to prevent app from crashing
    ds_course = web_course = android_course = ios_course = uiux_course = []
    resume_videos = interview_videos = []
import nltk
nltk.download('stopwords')


## Preprocessing functions 
def get_csv_download_link(df, filename, text):
    csv = df.to_csv(index=False)
    b64 = base64.b64encode(csv.encode()).decode()
    href = f'<a href="data:file/csv;base64,{b64}" download="{filename}">{text}</a>'
    return href

# To extract all the plain text from a PDF file
def pdf_reader(file):
    resource_manager = PDFResourceManager()
    fake_file_handle = io.StringIO()
    converter = TextConverter(resource_manager, fake_file_handle, laparams=LAParams())
    page_interpreter = PDFPageInterpreter(resource_manager, converter)
    with open(file, 'rb') as fh:
        for page in PDFPage.get_pages(fh, caching=True, check_extractable=True):
            page_interpreter.process_page(page)
    text = fake_file_handle.getvalue()
    converter.close()
    fake_file_handle.close()
    return text

#  To display a PDF file directly within the Streamlit web page.
def show_pdf(file_path):
    with open(file_path, "rb") as f:
        base64_pdf = base64.b64encode(f.read()).decode('utf-8')
    pdf_display = F'<iframe src="data:application/pdf;base64,{base64_pdf}" width="700" height="1000" type="application/pdf"></iframe>'
    st.markdown(pdf_display, unsafe_allow_html=True)

# To display a list of recommended courses to the user.
def course_recommender(course_list):
    st.subheader("Courses & Certificates Recommendations")
    c = 0
    rec_course = []
    no_of_reco = st.slider('Choose Number of Course Recommendations:', 1, 10, 5)
    random.shuffle(course_list)
    for c_name, c_link in course_list:
        c += 1
        st.markdown(f"({c}) [{c_name}]({c_link})")
        rec_course.append(c_name)
        if c == no_of_reco:
            break
    return rec_course


## Database Stuffs ##

# Database Connection
connection = pymysql.connect(host='localhost', port=3308, user='root', password='abhi@1221', db='cvvv')
cursor = connection.cursor()


# This function is responsible for inserting a complete record of a resume analysis session into the user_data table.
def insert_data(sec_token, ip_add, host_name, dev_user, os_name_ver, latlong, city, state, country, name, email, res_score, timestamp, no_of_pages, career_field, cand_level, skills, recommended_skills, courses, pdf_name):
    DB_table_name = 'user_data'
    insert_sql = """
    INSERT INTO user_data (
        sec_token, ip_add, host_name, dev_user, os_name_ver, latlong, city, state, country,
        Name, Email_ID, resume_score, Timestamp, Page_no, Predicted_Field, User_level,
        Actual_skills, Recommended_skills, Recommended_courses, pdf_name
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    rec_values = (
        str(sec_token), str(ip_add), host_name, dev_user, os_name_ver, str(latlong), city, state, country,
        name, email, str(res_score), timestamp, str(no_of_pages), career_field, cand_level,
        skills, recommended_skills, courses, pdf_name
    )
    cursor.execute(insert_sql, rec_values)
    connection.commit()

def insert_feedback(name, email, rating, feedback_text):
    insert_sql = """
    INSERT INTO user_feedback (name, email, rating, feedback_text)
    VALUES (%s, %s, %s, %s)
    """
    cursor.execute(insert_sql, (name, email, rating, feedback_text))
    connection.commit()




## Setting Page Configuration ##
st.set_page_config(
    page_title="AI Resume Analyzer",
)


## Utility: ATS-like scoring function ##
def calculate_resume_score(resume_text, career_field, cand_level, user_skills, skill_sets):
    """
    Returns: total_score (int 0-100), breakdown (dict)
    Components:
      - section_presence: up to 30
      - keyword_match: up to 30
      - action_verbs: up to 10
      - quantified_results: up to 10
      - advanced_skill_bonus: up to 15 (capped)
      - minor_checks: up to 5
    """
    text = resume_text.lower()
    breakdown = {
        "section_presence": 0,
        "keyword_match": 0,
        "action_verbs": 0,
        "quantified_results": 0,
        "advanced_bonus": 0,
        "minor_checks": 0
    }

    # 1) Section presence weighted by candidate level
    weights_by_level = {
        "Fresher": {"Objective": 10, "Skills": 25, "Projects": 20, "Experience": 10, "Education": 20, "Achievements": 15},
        "Intermediate": {"Objective": 5, "Skills": 20, "Projects": 15, "Experience": 20, "Education": 15, "Achievements": 15},
        "Experienced": {"Objective": 5, "Skills": 15, "Projects": 10, "Experience": 25, "Education": 10, "Achievements": 15}
    }
    weights = weights_by_level.get(cand_level, weights_by_level["Fresher"])
    section_score = 0
    # simple presence checks:
    if 'objective' in text or 'summary' in text:
        section_score += weights['Objective']
    if 'skills' in text or 'technical skills' in text:
        section_score += weights['Skills']
    if 'projects' in text or 'personal projects' in text:
        section_score += weights['Projects']
    if 'experience' in text or 'intern' in text or 'internship' in text:
        section_score += weights['Experience']
    if 'education' in text or 'academic' in text:
        section_score += weights['Education']
    if 'hobbies' in text or 'achievements' in text or 'certification' in text or 'certifications' in text:
        section_score += weights['Achievements']
    breakdown['section_presence'] = min(section_score, 30)  # cap at 30

    # 2) Keyword match (density) - up to 30 points
    keyword_score = 0
    if career_field and career_field in skill_sets:
        ideal_keywords = skill_sets[career_field].get('ideal', [])
        if ideal_keywords:
            matches = sum(1 for kw in ideal_keywords if kw.lower() in text)
            # density: fraction of ideal keywords found
            keyword_score = (matches / max(len(ideal_keywords), 1)) * 30
            keyword_score = min(keyword_score, 30)
    breakdown['keyword_match'] = round(keyword_score, 2)

    # 3) Action verbs (professional tone) - up to 10
    action_verbs = ['developed', 'implemented', 'analyzed', 'led', 'designed', 'optimized', 'created', 'managed', 'deployed', 'improved', 'trained', 'built']
    verb_count = sum(text.count(v) for v in action_verbs)
    if verb_count >= 6:
        breakdown['action_verbs'] = 10
    elif verb_count >= 3:
        breakdown['action_verbs'] = 6
    elif verb_count >= 1:
        breakdown['action_verbs'] = 3

    # 4) Quantified achievements detection - up to 10
    # counts % and numeric figures
    percent_matches = re.findall(r'\d+%', resume_text)
    number_matches = re.findall(r'\b\d{2,}\b', resume_text)  # two+ digit numbers
    quant_score = 0
    if len(percent_matches) >= 2:
        quant_score += 7
    elif len(percent_matches) >= 1:
        quant_score += 4
    if len(number_matches) >= 2:
        quant_score += 3
    elif len(number_matches) == 1:
        quant_score += 1
    breakdown['quantified_results'] = min(quant_score, 10)

    # 5) Advanced skills bonus - up to 15
    advanced_skills = []
    # define advanced skill lists per field (extend as needed)
    advanced_by_field = {
        'Data Science': ['transformer', 'transformers', 'llm', 'langchain', 'rag', 'retrieval-augmented', 'openai', 'huggingface', 'mlops', 'docker', 'kubernetes', 'aws', 'azure', 'serving', 'bentoml'],
        'Web Development': ['next.js', 'nextjs', 'typescript', 'graphql', 'microservices', 'docker', 'kubernetes', 'websockets', 'ssr', 'cdn'],
        'Android Development': ['jetpack', 'jetpack compose', 'mvvm', 'kotlin coroutines'],
        'IOS Development': ['swiftui', 'combine', 'arkit', 'coreml'],
        'UI-UX Development': ['design system', 'accessibility', 'microinteraction', 'ux research', 'a11y']
    }
    adv_list = advanced_by_field.get(career_field, []) if career_field else []
    adv_found = [s for s in adv_list if s in text]
    if adv_found:
        bonus = min(len(adv_found) * 3, 15)  # 3 points per advanced skill, cap 15
        breakdown['advanced_bonus'] = bonus
        advanced_skills = adv_found
    else:
        breakdown['advanced_bonus'] = 0

    # 6) Minor checks (contact info, page length) - up to 5 points
    minor = 0
    if re.search(r'\b[\w\.-]+@[\w\.-]+\.\w+\b', resume_text):
        minor += 2
    if resume_text and len(resume_text.split()) > 200:
        minor += 3
    breakdown['minor_checks'] = min(minor, 5)

    # Sum up and normalize to 100
    total = 0
    total += breakdown['section_presence']         # up to 30
    total += breakdown['keyword_match']            # up to 30
    total += breakdown['action_verbs']             # up to 10
    total += breakdown['quantified_results']       # up to 10
    total += breakdown['advanced_bonus']           # up to 15
    total += breakdown['minor_checks']             # up to 5

    total = int(min(round(total), 100))
    # what's missing: return advanced_skills for display
    breakdown['advanced_found'] = advanced_skills
    breakdown['total'] = total
    return total, breakdown


## Main function run() ##
def run():
    # This part of the code ensures that the necessary database and table structure are ready to accept data.
    # Creating Database and Table
    db_sql = """CREATE DATABASE IF NOT EXISTS CV;"""
    cursor.execute(db_sql)
    DB_table_name = 'user_data'
    table_sql = "CREATE TABLE IF NOT EXISTS " + DB_table_name + """
                     (ID INT NOT NULL AUTO_INCREMENT,
                     sec_token VARCHAR(20) NOT NULL,
                     ip_add VARCHAR(50) NULL,
                     host_name VARCHAR(50) NULL,
                     dev_user VARCHAR(50) NULL,
                     os_name_ver VARCHAR(50) NULL,
                     latlong VARCHAR(50) NULL,
                     city VARCHAR(50) NULL,
                     state VARCHAR(50) NULL,
                     country VARCHAR(50) NULL,
                     Name VARCHAR(500) NOT NULL,
                     Email_ID VARCHAR(500) NOT NULL,
                     resume_score VARCHAR(8) NOT NULL,
                     Timestamp VARCHAR(50) NOT NULL,
                     Page_no VARCHAR(5) NOT NULL,
                     Predicted_Field BLOB NOT NULL,
                     User_level BLOB NOT NULL,
                     Actual_skills BLOB NOT NULL,
                     Recommended_skills BLOB NOT NULL,
                     Recommended_courses BLOB NOT NULL,
                     pdf_name VARCHAR(50) NOT NULL,
                     PRIMARY KEY (ID));
                     """
    cursor.execute(table_sql)

    #  Collecting User Information 
    sec_token = secrets.token_urlsafe(12)
    host_name = socket.gethostname()
    ip_add = socket.gethostbyname(host_name)
    dev_user = os.getlogin()
    os_name_ver = platform.system() + " " + platform.release()
    g = geocoder.ip('me')
    latlong = g.latlng
    geolocator = Nominatim(user_agent="http")
    city, state, country = "Unknown", "Unknown", "Unknown"
    try:
        location = geolocator.reverse(latlong, language='en')
        address = location.raw.get('address', {})
        city = address.get('city', 'Unknown')
        state = address.get('state', 'Unknown')
        country = address.get('country', 'Unknown')
    except:
        pass

    # Upload Resume
    st.markdown('''<h5 style='text-align: left; color: #FAFAFA;'>Upload Your Resume</h5>''', unsafe_allow_html=True)
    pdf_file = st.file_uploader("Upload your Resume below", type=["pdf"])

    # Processing the Uploaded File
    if pdf_file is not None:
        with st.spinner('Doing the necessary actions...'):
            time.sleep(1)

        # saving the uploaded resume to folder
        os.makedirs('./Uploaded_Resumes/', exist_ok=True)
        save_image_path = './Uploaded_Resumes/' + pdf_file.name
        pdf_name = pdf_file.name
        with open(save_image_path, "wb") as f:
            f.write(pdf_file.getbuffer())
        show_pdf(save_image_path)

        # parsing and extracting whole resume
        resume_data = ResumeParser(save_image_path).get_extracted_data() # the code uses the pyresparser library to analyze the PDF file
        if resume_data:
            # Get the whole resume data into resume_text
            resume_text = pdf_reader(save_image_path)

            # ) Categorizing Candidate Experience Level
            cand_level = ''
            if resume_data.get('no_of_pages', 0) < 1:
                if resume_data.get('name') is None and resume_data.get('email') is None:
                    cand_level = "Invalid"
                    st.error("Error: Could not parse resume. Please ensure it is a text-based PDF and not a scanned image.")
                else:
                    cand_level = "Fresher"
                    st.markdown('''<h4 style='text-align: left; color: #d73b5c;'>You are at Fresher level!</h4>''', unsafe_allow_html=True)
            elif 'INTERN' in resume_text.upper():
                cand_level = "Intermediate"
                st.markdown('''<h4 style='text-align: left; color: #1ed760;'>You are at intermediate level!</h4>''', unsafe_allow_html=True)
            elif 'EXPERIENCE' in resume_text.upper():
                cand_level = "Experienced"
                st.markdown('''<h4 style='text-align: left; color: #fba171;'>You are at experience level!''', unsafe_allow_html=True)
            else:
                cand_level = "Fresher"
                st.markdown('''<h4 style='text-align: left; color: #fba171;'>You are at Fresher level!!''', unsafe_allow_html=True)

            ## Skills Analyzing and Recommendation 
            st.subheader("Skills Analysis & Recommendations")

            # Display the user's current skills --> Core recommendation Engine
            user_skills = [skill.lower() for skill in resume_data.get('skills', [])]
            # streamlit- tags library
            st_tags(label='### Your Current Skills:', text='Skills identified from your resume.', value=user_skills, key='user_skills')

            # Define keyword and ideal skill sets for each field (extended with advanced)
            skill_sets = {
                'Data Science': {
                    'keywords': ['tensorflow', 'keras', 'pytorch', 'machine learning', 'deep learning', 'flask', 'streamlit'],
                    'ideal': ['python', 'sql', 'r', 'data visualization', 'predictive analysis', 'statistical modeling', 'data mining', 'clustering', 'classification', 'data analytics', 'keras', 'pytorch', 'scikit-learn', 'tensorflow', 'flask', 'streamlit'],
                },
                'Web Development': {
                    'keywords': ['react', 'django', 'node js', 'react js', 'php', 'laravel', 'magento', 'wordpress', 'javascript', 'angular js', 'c#', 'asp.net', 'flask'],
                    'ideal': ['html', 'css', 'javascript', 'react', 'angular', 'vue.js', 'node.js', 'express.js', 'django', 'flask', 'sql', 'nosql', 'git', 'restful apis', 'graphql']
                },
                'Android Development': {
                    'keywords': ['android', 'android development', 'flutter', 'kotlin', 'xml', 'kivy'],
                    'ideal': ['java', 'kotlin', 'android sdk', 'xml', 'restful apis', 'git', 'sqlite', 'firebase', 'flutter', 'react native', 'gradle']
                },
                'IOS Development': {
                    'keywords': ['ios', 'ios development', 'swift', 'cocoa', 'cocoa touch', 'xcode'],
                    'ideal': ['swift', 'objective-c', 'xcode', 'uikit', 'core data', 'swiftui', 'git', 'restful apis', 'cocoapods', 'carthage']
                },
                'UI-UX Development': {
                    'keywords': ['ux', 'adobe xd', 'figma', 'zeplin', 'balsamiq', 'ui', 'prototyping', 'wireframes', 'user research', 'user experience'],
                    'ideal': ['ui design', 'ux design', 'user research', 'wireframing', 'prototyping', 'figma', 'sketch', 'adobe xd', 'invision', 'usability testing']
                }
            }

            # Predict the job field
            career_field = ''
            for field, data in skill_sets.items():
                if any(skill in data['keywords'] for skill in user_skills):
                    career_field = field
                    break

            # Perform skill gap analysis and display recommendations
            missing_skills = []
            if career_field:
                st.success(f"**Our analysis suggests you are a good fit for {career_field} roles.**")
                ideal_skills = set(skill_sets[career_field]['ideal'])
                user_skills_set = set(user_skills)
                missing_skills = sorted(list(ideal_skills - user_skills_set))
                
                if missing_skills:
                    st_tags(label='### Recommended Skills for You:', text='Consider adding these  to improve your profile.', value=missing_skills, key='rec_skills')
                else:
                    st.success(" You have a strong and comprehensive skill set for this field! No major skill gaps were found.")
            else:
                st.warning("Could not determine a specific tech field based on your resume's skills. Recommendations are currently unavailable.")

            # Initialize variables that will be saved to the database later
            recommended_skills = missing_skills if career_field else [] # If a career field (career_field) was successfully predicted, it stores the list of missing_skills. Otherwise, it stores an empty list
            rec_course = '' # This is initialized as an empty string, likely a placeholder for course recommendations

            # === New ATS-like Scoring ===
            total_score, breakdown = calculate_resume_score(resume_text, career_field, cand_level, user_skills, skill_sets)

            # Visual display: breakdown
            st.subheader("Resume Score (ATS-style)")
            st.metric("Total Score", f"{total_score}/100")

            # show breakdown bars (normalized to their respective maxes)
            st.write("### Score Breakdown")
            st.write(f"- Section presence: {breakdown['section_presence']}/30")
            st.progress(int((breakdown['section_presence'] / 30) * 100))
            st.write(f"- Keyword match: {breakdown['keyword_match']}/30")
            st.progress(int((breakdown['keyword_match'] / 30) * 100))
            st.write(f"- Action verbs (tone): {breakdown['action_verbs']}/10")
            st.progress(int((breakdown['action_verbs'] / 10) * 100))
            st.write(f"- Quantified results: {breakdown['quantified_results']}/10")
            st.progress(int((breakdown['quantified_results'] / 10) * 100))
            st.write(f"- Advanced skill bonus: {breakdown['advanced_bonus']}/15")
            st.progress(int((breakdown['advanced_bonus'] / 15) * 100))
            st.write(f"- Minor checks: {breakdown['minor_checks']}/5")
            st.progress(int((breakdown['minor_checks'] / 5) * 100))

            # Helpful feedback
            if breakdown.get('advanced_found'):
                st.success(f"Advanced skills detected: {', '.join(breakdown['advanced_found'])}")
            else:
                st.info("No advanced field-specific tools detected. Consider adding LLM/MLOps/Cloud/Containers if relevant.")

            # Before saving the data, the code generates a precise timestamp.
            ts = time.time()
            cur_date = datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d')
            cur_time = datetime.datetime.fromtimestamp(ts).strftime('%H:%M:%S')
            timestamp = str(cur_date + '_' + cur_time)

            # Calling insert_data (store the total_score)
            insert_data(str(sec_token), str(ip_add), host_name, dev_user, os_name_ver, str(latlong), city, state, country, resume_data.get('name'), resume_data.get('email'), str(total_score), timestamp, str(resume_data.get('no_of_pages')), career_field, cand_level, str(resume_data.get('skills')), str(recommended_skills), str(rec_course), pdf_name)

            # Logical video recommendation based on predicted field
            st.header("**Bonus Videos & Courses Tailored to Your Field**")

            def show_video_or_course(title, link):
                # Detect YouTube links and embed; otherwise render as clickable course link
                if "youtube.com/watch?v=" in link:
                    video_id = link.split("watch?v=")[-1].split("&")[0]
                    embed_link = f"https://www.youtube.com/embed/{video_id}"
                    st.markdown(f"🎥 **{title}**")
                    st.video(embed_link)
                elif "youtu.be/" in link:
                    video_id = link.split("youtu.be/")[-1].split("?")[0]
                    embed_link = f"https://www.youtube.com/embed/{video_id}"
                    st.markdown(f"🎥 **{title}**")
                    st.video(embed_link)
                else:
                    # Non-video course (Coursera, Udemy, etc.)
                    st.markdown(f"📘 **[{title}]({link})** — *(External course link)*")

            if career_field == 'Data Science' and ds_course:
                video_title, video_link = random.choice(ds_course)
                show_video_or_course(video_title, video_link)

            elif career_field == 'Web Development' and web_course:
                video_title, video_link = random.choice(web_course)
                show_video_or_course(video_title, video_link)

            elif career_field == 'Android Development' and android_course:
                video_title, video_link = random.choice(android_course)
                show_video_or_course(video_title, video_link)

            elif career_field == 'IOS Development' and ios_course:
                video_title, video_link = random.choice(ios_course)
                show_video_or_course(video_title, video_link)

            elif career_field == 'UI-UX Development' and uiux_course:
                video_title, video_link = random.choice(uiux_course)
                show_video_or_course(video_title, video_link)

            else:
                # fallback if no field detected - show generic resume/interview videos (YouTube style)
                if resume_videos:
                    rv = random.choice(resume_videos)
                    # convert embed if youtube short link found
                    if "youtu" in rv:
                        if "watch?v=" in rv:
                            vid = rv.split("watch?v=")[-1].split("&")[0]
                            st.video(f"https://www.youtube.com/embed/{vid}")
                        elif "youtu.be/" in rv:
                            vid = rv.split("youtu.be/")[-1].split("?")[0]
                            st.video(f"https://www.youtube.com/embed/{vid}")
                        else:
                            st.video(rv)
                    else:
                        st.markdown(f"[Resume resource]({rv})")
                if interview_videos:
                    iv = random.choice(interview_videos)
                    if "youtu" in iv:
                        if "watch?v=" in iv:
                            vid = iv.split("watch?v=")[-1].split("&")[0]
                            st.video(f"https://www.youtube.com/embed/{vid}")
                        elif "youtu.be/" in iv:
                            vid = iv.split("youtu.be/")[-1].split("?")[0]
                            st.video(f"https://www.youtube.com/embed/{vid}")
                        else:
                            st.video(iv)
                    else:
                        st.markdown(f"[Interview resource]({iv})")

            st.header("**Bonus Video for Resume Writing Tips**")
            resume_vid = random.choice(resume_videos)
            st.video(resume_vid)

            st.header("**Bonus Video for Interview Tips**")
            interview_vid = random.choice(interview_videos)
            st.video(interview_vid)

        

            # ========================
            # 💬 USER FEEDBACK SECTION
            # ========================
            st.markdown("---")
            st.header("💬 Share Your Feedback")

            with st.form("feedback_form"):
                fb_name = st.text_input("Your Name:")
                fb_email = st.text_input("Your Email (optional):")
                fb_rating = st.slider("Rate your experience (1 = Poor, 5 = Excellent):", 1, 5, 3)
                fb_text = st.text_area("Your Feedback:")
                
                submitted = st.form_submit_button("Submit Feedback")
                if submitted:
                    if fb_text.strip() == "":
                        st.warning("Please enter some feedback before submitting.")
                    else:
                        insert_feedback(fb_name, fb_email, fb_rating, fb_text)
                        st.success("✅ Thank you! Your feedback has been submitted.")


        else:
            st.error('Something went wrong..')
# Calling the main function
run()
