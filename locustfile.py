import random
from locust import HttpUser, task, between

class MonolithChatUser(HttpUser):
    # Wait 1-3 seconds between each question (task)
    wait_time = between(1, 3)

    # More variety gives a more realistic test.
    QUESTIONS = [
        "What is the ruling on fasting for a traveler?",
        "Why did Prophet Muhammad (Peace be Upon Him) migrate to Madinah?",
        "When a man dies leaving his wife and children, who will take the ownership of his wealth?",
        "What are the five pillars of Islam?",
        "Is Wudu obligatory for performing Salat?",
        "Explain the concept of Tawhid.",
        "What are the conditions of Inheritance in Islam?",
        "What is the ruling on fasting during the holy month of Ramadan?",
        "What are the main sources of Islamic rulings?",
        "Why is issuing a fatwa considered a serious responsibility in Islam?",
        "Why is Ijtihad considered important in Islamic law?",
        "What do you mean by Usul al-Fiqh or The Principles of Fiqh?",
        "What are the forbidden acts during Ihram for men and women?",
        "What happens to the person in the afterlife who does not pray?",
        "Why drinking wine is prohibited in Islam?",
        "What happened in the war of Badr?",
        "What is the ruling on Zakat?",
        "For whom performing Hajj is obligatory?",
        "Who was Umar ibn al-Khattab?",
        "Who was Abu Bakr?",
        "Who are the four Caliphs in Islam?",
        "What happened in the Battle of Uhud?",
        "On what conditions a person is considered as a Musafir?",
        "What is the difference between a man and a woman in terms of Inheritance?",
        "Who is the last Prophet of Allah?",
        "Is wearing perfume considered as Haram?",
        "How to perform Wudu (ablution)?",
        "Who won in the battle of Badr?",
        "Who was the first Prophet of Allah?",
        "Will my Wudu (ablution) be broken if I start to bleed?"

    ]

    @task
    def ask_rag_question(self):
        # 1. Pick a random question
        question_text = random.choice(self.QUESTIONS)
        
        # 2. Define the API endpoint (from your app_api.py)
        endpoint = "/chat"
        
        # 3. Define the JSON payload (must match your ChatRequest Pydantic model)
        payload = {
            "question": question_text
        }
        
        # 4. Send the POST request. 
        # We 'name' it to group all requests under one entry in the Locust UI.
        self.client.post(
            endpoint, 
            json=payload, 
            name="/chat [RAG Query]"
        )

    def on_start(self):
        # This part runs once when a virtual user is "hatched"
        # You could use this for login, but your API doesn't require it.
        pass