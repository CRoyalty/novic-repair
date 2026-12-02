# Novice Repair

## Project Overview

For our research project, we developed **Novice Repair**, a prototype designed to help beginners identify, understand, and correct logical errors in short Python programs.

Our goal was to create a tool that suggests small corrections without unnecessarily changing the student's original code, function names, variable names, or overall approach. We also wanted the explanations to be simple enough for beginners to understand what went wrong and why the correction works.

We built Novice Repair around existing large language models (LLMs), rather than training a new AI model from scratch.

Our research focuses on comparing debugging assistance **with and without context**, to see whether providing information about what a program is supposed to do helps an LLM give better explanations and corrections.

## How to Run Our Application

To run Novice Repair, follow these steps:

1. Extract the project ZIP file and open the extracted folder in VS Code.
2. Open **Terminal → New Terminal** in VS Code.
3. Make sure you are in the folder containing `app.py`.
4. Run the following command:

   ```bash
   python3 app.py
   ```

5. Once the application starts, open the local address displayed in the terminal. The default address is http://127.0.0.1:8765. The application may also open automatically in your browser.
6. Keep the terminal running while using the application. To stop it, press **Control + C**.

We built the application to run locally using Python's built-in `http.server`.

## How to Use Novice Repair

We designed the application to allow users to try our provided examples or test their own Python code.


### Option 1: Try Our Sample Programs

On the **Fix my code** screen, we included sample Python programs containing logical errors.

Users can select an example and load it into the application to see how the debugging feedback is presented.

Some of these examples include prewritten corrections and explanations to demonstrate how our tool works. These are saved examples, not newly generated ChatGPT responses.


### Option 2: Test Your Own Python Code

We also added an option that allows users to paste their own Python programs into Novice Repair.

Here's how it works:

1. Paste your Python code into the **Your Python code** section.
2. In the **What should it do?** section, describe what you expect the program to do. You can also include an example of the expected output.
3. Click **Copy prompt** to copy the debugging prompt prepared by our application.
4. Open ChatGPT, paste the prompt, and generate a response.
5. Return to Novice Repair, select the option to bring back an LLM answer, and paste the response.
6. The application then displays the identified error, suggested correction, explanation, and changes made to the code.


For our student testing, **we used this manual ChatGPT approach rather than connecting directly through an API**.

Although we included optional API integration code in our project, we did not use it during the reported experiments.

We also included some checks for supported Python functions to help examine the suggested corrections. However, we understand that passing a few checks does not necessarily mean a program will work correctly for every possible input.

## Our Research Comparison

The main purpose of our research was to investigate whether giving an LLM additional context improves the debugging assistance it provides to beginner programmers.

We compared two approaches:

**1. Without Context (Code-Only Approach)**

In this approach, we provided the LLM with the student's Python code without explaining what the program was supposed to accomplish.

We wanted to observe how the LLM would identify and correct errors when it had limited information about the student's intentions.

**2. With Context (Context-Aware Approach)**

In this approach, we provided the LLM with the student's Python code, along with a description of the intended task and, where available, examples of the expected results.

Our goal was to see whether this additional information would help the LLM identify the correct logical error, suggest a minimal correction, and provide a clearer explanation.

We also designed a separate **Research comparison** section in our application to help prepare prompts for both approaches.

Throughout our project, we emphasized preserving the student's original coding approach rather than unnecessarily rewriting the entire program.

## Our Dataset and Student Testing

For our methodology, we prepared **25 short Python programs containing logical errors**. These programs covered common beginner mistakes, such as incorrect conditions, counting errors, and loop boundary mistakes.

To evaluate our approach, we conducted a small study involving **10 students** who compared debugging assistance with and without context.

We wanted to understand which approach they found easier to follow and more helpful when identifying and correcting logical errors.

### Our Results

Based on the results reported in our presentation:

- **9 out of 10 students** indicated that the context-aware approach was more helpful.
- The context-aware approach received an overall average rating of **4.8 out of 5**.
- The approach without context received an overall average rating of **3.6 out of 5**.

During our testing, we also included a small number of real student-written Python programs alongside our prepared examples.

From the feedback we collected, students generally found the context-aware explanations more useful because they helped them understand the error, identify what needed to change, and follow the reasoning behind the correction.

## Conclusion

Through Novice Repair, we explored how providing additional context can improve the usefulness of LLM-assisted debugging for beginner Python programmers.

Our results suggest that context-aware assistance can make debugging explanations clearer and more helpful to beginners.

We also learned that it is important to preserve a student's original approach so that the correction supports their learning instead of simply replacing their work with a completely different solution.

Although our study involved a small number of participants, the feedback was encouraging.

Moving forward, we believe Novice Repair could be improved through more extensive testing, a larger dataset, and further development of the application's debugging features.

**Overall, our goal was not just to help students fix their code, but to help them understand their mistakes and learn from them.**

## Main project files

| File or folder | Purpose |
| --- | --- |
| `app.py` | Starts the local Python HTTP server and handles application requests. |
| `web/index.html` | Page structure and inputs. |
| `web/styles.css` | Visual design and responsive layout. |
| `web/app.js` | Frontend interaction and display of results. |
| `workflow.py` | Prepares prompts, processes responses, and handles repair evaluation. |
| `safe_python.py` | Contains the restricted checking logic for supported Python functions. |
| `model_adapter.py` | Optional model-provider connection code, not used for the reported manual ChatGPT study. |
| `data/tasks.json` | Supplied Python exercise records. |
| `run_study.py`, `analyze_results.py` | Research collection and analysis utilities included in the ZIP. |
| `test_system.py`, `validate_project.py` | Technical test and validation scripts included in the ZIP. |
| `REFERENCES.md` | Research and technical references. |

Other supporting scripts and results may also be present in the ZIP. They are not required to understand the basic manual ChatGPT demonstration.

## Limitations and future work

Our Project had mainly four limitations: a small group of 10 participants, a focus on beginner Python, no live API integration during the reported testing, and limited coverage of complex errors. Future work includes testing more students and additional real student programs, separating the effects of context and preservation instructions, and assessing actual learning rather than only students' ratings.

## References

See `REFERENCES.md` for the research references presented on Slide 15.
