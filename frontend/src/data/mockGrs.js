// Holds mock Maharashtra Government Resolution metadata, summaries, and Q&A citation entries.
// Keeps response structures aligned with docs/data-format.md so backend integration is seamless.
// Includes the official 2026 Law College GR alongside two demo resolutions for multi-tab testing.

export const MOCK_GRS = [
  {
    gr_id: '202612081144530308',
    gr_number: 'मान्यता-२०२६/ई:८११२१२/मशि-४',
    gr_number_ascii: 'Manyata-2026/E:811212/Mashi-4',
    gr_date: '2026-12-08',
    display_date: '08 Dec 2026',
    department: 'Higher & Technical Education',
    department_mr: 'उच्च व तंत्र शिक्षण विभाग',
    short_title: 'Law College Approval Extension (2027–28)',
    subject:
      'शैक्षणिक वर्ष २०२७-२८ करीता नवीन विधी महाविद्यालयाच्या अंतिम मान्यतेस मुदतवाढ देणेबाबत',
    subject_en:
      'Extension of final approval for New Law College (Yashwant Law College, Yerwada, Pune) for Academic Year 2027–28.',
    language: 'mr',
    num_pages: 3,
    pdf_path: '/mock-pdfs/202612081144530308.pdf',
    is_official: true,
    suggested_questions: [
      'Summarise this GR in five lines',
      'Which college, society and course does this GR apply to?',
      'Why was the extension granted and what condition was excluded?',
      'या शासन निर्णयाचा संगणक संकेतांक व स्वाक्षरी कोणाची आहे?',
    ],
    summary_points: [
      {
        text: 'Grants an extension for Academic Year 2027–28 to Yashwant Law College, Yerwada, Pune (operated by People’s Education Society, Mumbai) for the 3-year LL.B. degree under Savitribai Phule Pune University.',
        page: 1,
      },
      {
        text: 'Approval was delayed because affiliation with the Bar Council of India remained pending; an earlier extension covered AY 2026–27.',
        page: 2,
      },
      {
        text: 'Following the Bombay High Court order dated 28.09.2026 (WP No. 12690/2026), final approval continues on a permanent non-grant (कायम विनाअनुदान) basis.',
        page: 2,
      },
      {
        text: 'All terms from the 15.07.2024 GR apply except Condition No. 9 (अट क्र. ९ वगळता).',
        page: 2,
      },
      {
        text: 'Issued digitally under Computer Code 202612081144530308 by Jayshree Jaideep Pawar, Section Officer, with copies to DHE Pune and Savitribai Phule Pune University.',
        page: 3,
      },
    ],
    initial_messages: [
      {
        id: 'init-q-1',
        role: 'user',
        text: 'Which college and course does this GR apply to, and until when is approval extended?',
      },
      {
        id: 'init-a-1',
        role: 'assistant',
        status: 'ok',
        language: 'en',
        text:
          'This GR applies to Yashwant Law College, Yerwada, Pune (run by People’s Education Society, Fort, Mumbai) under Savitribai Phule Pune University for the Humanities — Bachelor of Laws (LL.B.) Three-Year programme.\n\n' +
          'Because Bar Council of India affiliation was pending, and considering the Bombay High Court order dated 28.09.2026 (Writ Petition No. 12690/2026), the college’s permanent non-grant final approval is extended for Academic Year 2027–28.',
        citations: [
          {
            gr_id: '202612081144530308',
            gr_number: 'मान्यता-२०२६/ई:८११२१२/मशि-४',
            page: 1,
            paragraph: 2,
            quote:
              'सावित्रीबाई फुले पुणे विद्यापीठ, पुणे — पीपल्स एज्युकेशन सोसायटी ... यशवंत विधी महाविद्यालय पत्ता: येरवडा, ता: पुणे ... मानवविज्ञान- बॅचलर ऑफ लॉज (एल.एल.बी.) तीन वर्ष',
            verified: true,
            highlight: [{ x0: 70, y0: 518, x1: 526, y1: 616 }],
          },
          {
            gr_id: '202612081144530308',
            gr_number: 'मान्यता-२०२६/ई:८११२१२/मशि-४',
            page: 2,
            paragraph: 2,
            quote:
              'कायम विनाअनुदान तत्वावर दिलेल्या अंतिम मान्यतेस शैक्षणिक वर्ष २०२७-२८ करीता मुदतवाढ देण्यात येत आहे.',
            verified: true,
            highlight: [{ x0: 66, y0: 152, x1: 536, y1: 258 }],
          },
        ],
      },
    ],
    qa_entries: [
      {
        keywords: ['summarise', 'summarize', 'summary', 'five lines', 'overview', 'सारांश'],
        language: 'en',
        answer:
          '• Subject: Extends final approval for a new Law College for Academic Year 2027–28.\n' +
          '• Institution: Yashwant Law College, Yerwada, Pune (People’s Education Society, Mumbai), offering a 3-year LL.B. under Savitribai Phule Pune University.\n' +
          '• Reason: Pending Bar Council of India affiliation and Bombay High Court order dated 28.09.2026 in WP No. 12690/2026.\n' +
          '• Terms: Granted on a permanent non-grant basis; all terms from the 15.07.2024 GR apply except Condition No. 9.\n' +
          '• Authentication: Computer Code 202612081144530308, digitally signed on 08.12.2026 by Section Officer Jayshree Jaideep Pawar.',
        citations: [
          {
            page: 1,
            paragraph: 1,
            quote: 'शैक्षणिक वर्ष २०२७-२८ करीता नवीन विधी महाविद्यालयाच्या अंतिम मान्यतेस मुदतवाढ देणेबाबत.',
            highlight: [{ x0: 315, y0: 54, x1: 520, y1: 108 }],
          },
          {
            page: 2,
            paragraph: 2,
            quote: 'कायम विनाअनुदान तत्वावर दिलेल्या अंतिम मान्यतेस शैक्षणिक वर्ष २०२७-२८ करीता मुदतवाढ देण्यात येत आहे.',
            highlight: [{ x0: 66, y0: 152, x1: 536, y1: 258 }],
          },
          {
            page: 2,
            paragraph: 3,
            quote: 'संदर्भ क्र.२ येथील शासन निर्णयान्वये नमूद केलेल्या अटी व शर्तीमधील अट क्र.९ वगळता उर्वरित सर्व अटी व शर्ती लागू राहतील.',
            highlight: [{ x0: 66, y0: 264, x1: 536, y1: 302 }],
          },
        ],
      },
      {
        keywords: ['college', 'society', 'university', 'course', 'll.b', 'llb', 'pune', 'yashwant', 'महाविद्यालय', 'संस्था', 'कोर्स', 'विद्यापीठ'],
        language: 'en',
        answer:
          'The resolution applies to Yashwant Law College, located at Yerwada, Taluka Pune (Municipal Corporation limits), Dist. Pune – 411006, operated by People’s Education Society (Anand Bhavan, Fort, Mumbai – 400023).\n\n' +
          'It is affiliated with Savitribai Phule Pune University, Pune for the Humanities — Bachelor of Laws (LL.B.) Three-Year degree programme, originally approved for AY 2024–25 under Section 109 of the Maharashtra Public Universities Act, 2016.',
        citations: [
          {
            page: 1,
            paragraph: 2,
            quote: 'पीपल्स एज्युकेशन सोसायटी ... यशवंत विधी महाविद्यालय पत्ता: येरवडा, ता: पुणे ... मानवविज्ञान- बॅचलर ऑफ लॉज (एल.एल.बी.) तीन वर्ष',
            highlight: [{ x0: 70, y0: 518, x1: 526, y1: 616 }],
          },
          {
            page: 1,
            paragraph: 1,
            quote: 'महाराष्ट्र सार्वजनिक विद्यापीठ अधिनियम, २०१६ मधील कलम १०९ ... शैक्षणिक वर्ष २०२४-२५ साठी अंतिम मान्यता देण्यात आलेली आहे.',
            highlight: [{ x0: 66, y0: 406, x1: 536, y1: 482 }],
          },
        ],
      },
      {
        keywords: ['why', 'delay', 'extension', 'reason', 'condition', 'non-grant', 'grant', 'bar council', 'court', 'writ', 'मुदतवाढ', 'अट', 'विनाअनुदान', 'न्यायालय'],
        language: 'en',
        answer:
          'The college was originally meant to start in AY 2024–25 or 2025–26, but could not commence within the prescribed period because its affiliation application before the Bar Council of India (भारतीय विधीज्ञ परिषद) remained pending (an earlier extension was granted for AY 2026–27).\n\n' +
          'Taking into account the Bombay High Court order dated 28.09.2026 (Writ Petition No. 12690/2026) and the BCI approval delay, the Government extended permanent non-grant (कायम विनाअनुदान) final approval for AY 2027–28. All conditions from the 15.07.2024 GR remain applicable except Condition No. 9 (अट क्र. ९ वगळता).',
        citations: [
          {
            page: 2,
            paragraph: 1,
            quote: 'भारतीय विधीज्ञ परिषदेकडे संलग्नीकरणाचा अर्ज अद्याप प्रलंबित असल्यामुळे महाविद्यालय विहित कालमर्यादेत सुरू झाले नाही.',
            highlight: [{ x0: 66, y0: 56, x1: 536, y1: 147 }],
          },
          {
            page: 2,
            paragraph: 2,
            quote: 'रिट याचिका क्र. १२६९०/२०२६ ... दि. २८.०९.२०२६ रोजी दिलेले आदेश ... कायम विनाअनुदान तत्वावर शैक्षणिक वर्ष २०२७-२८ करीता मुदतवाढ देण्यात येत आहे.',
            highlight: [{ x0: 66, y0: 152, x1: 536, y1: 258 }],
          },
          {
            page: 2,
            paragraph: 3,
            quote: 'अटी व शर्तीमधील अट क्र.९ वगळता उर्वरित सर्व अटी व शर्ती संबंधित अंतिम मान्यतेच्या अनुषंगाने लागू राहतील.',
            highlight: [{ x0: 66, y0: 264, x1: 536, y1: 302 }],
          },
        ],
      },
      {
        keywords: ['code', 'sign', 'signed', 'officer', 'pawar', 'copy', 'copies', 'distribution', 'संकेतांक', 'स्वाक्षरी', 'पवार', 'कोणाची', 'प्रत'],
        language: 'mr',
        answer:
          'या शासन निर्णयाचा संगणक संकेतांक २०२६१२०८११४४५३०३०८ असून तो www.maharashtra.gov.in या संकेतस्थळावर उपलब्ध आहे. हा आदेश कार्यासन अधिकारी जयश्री जयदीप पवार (Jayshree Jaideep Pawar) यांनी दिनांक ०८.१२.२०२६ रोजी डिजीटल स्वाक्षरीने साक्षांकित केला आहे.\n\n' +
          'याची प्रत मा. राज्यपाल, मुख्यमंत्री, उपमुख्यमंत्री, उच्च व तंत्र शिक्षण मंत्री, सीईटी कक्ष, प्रवेश नियामक प्राधिकरण तसेच पुणे येथील उच्च शिक्षण संचालक व सावित्रीबाई फुले पुणे विद्यापीठाच्या कुलसचिवांना पाठविण्यात आली आहे.',
        citations: [
          {
            page: 2,
            paragraph: 4,
            quote: 'संगणक संकेतांक २०२६१२०८११४४५३०३०८ ... डिजीटल स्वाक्षरीने साक्षांकित करुन काढण्यात येत आहे. (जयश्री पवार)',
            highlight: [{ x0: 66, y0: 308, x1: 536, y1: 363 }, { x0: 278, y0: 401, x1: 528, y1: 496 }],
          },
          {
            page: 3,
            paragraph: 1,
            quote: '१०) संचालक, उच्च शिक्षण संचालनालय, पुणे ११) कुलसचिव, सावित्रीबाई फुले पुणे विद्यापीठ, पुणे',
            highlight: [{ x0: 76, y0: 58, x1: 338, y1: 140 }],
          },
        ],
      },
      {
        keywords: ['reference', 'act', 'section', '109', 'date', 'gr number', 'संदर्भ', 'दिनांक', 'कलम'],
        language: 'en',
        answer:
          'This GR (No. मान्यता-२०२६/ई:८११२१२/मशि-४, dated 08 December 2026) cites Section 109 of the Maharashtra Public Universities Act, 2016 along with five references: earlier GRs dated 15.09.2017, 15.07.2024, and 10.08.2026, People’s Education Society’s application dated 06.10.2026, and Bombay High Court orders in WP No. 12690/2026.',
        citations: [
          {
            page: 1,
            paragraph: 1,
            quote: 'संदर्भ १ ते ५: दि. १५.०९.२०१७, दि. १५.०७.२०२४, दि. १०.०८.२०२६, अर्ज दि. ०६.१०.२०२६, रिट याचिका क्र. १२६९०/२०२६',
            highlight: [{ x0: 66, y0: 229, x1: 532, y1: 396 }],
          },
        ],
      },
    ],
  },
  {
    gr_id: 'EDU-2024-CR-18',
    gr_number: 'EDU-2024/CR-18',
    gr_number_ascii: 'EDU-2024/CR-18',
    gr_date: '2024-06-12',
    display_date: '12 Jun 2024',
    department: 'Higher & Technical Education',
    department_mr: 'उच्च व तंत्र शिक्षण विभाग',
    short_title: 'Higher Education — Scholarship Guidelines',
    subject: 'Revised Guidelines for State Higher Education Merit-cum-Means Scholarship Scheme (2024–25)',
    subject_en: 'Revised Guidelines for State Higher Education Merit-cum-Means Scholarship Scheme (2024–25)',
    language: 'en',
    num_pages: 2,
    pdf_path: '/mock-pdfs/EDU-2024-CR-18.pdf',
    is_official: false,
    suggested_questions: [
      'What does this GR say about scholarship eligibility?',
      'Summarise this GR in five lines',
      'What is the application deadline on MahaDBT?',
    ],
    summary_points: [
      { text: 'Covers domicile Maharashtra students admitted via CAP in recognised Government/aided colleges.', page: 1 },
      { text: 'Requires annual family income ≤ Rs. 8,00,000 and minimum 75% attendance for renewal.', page: 1 },
      { text: 'Reimburses 100% tuition fee and 50% exam fee via DBT in two instalments (October and March).', page: 2 },
      { text: 'MahaDBT portal window runs from 15 July to 31 October; college verification within 15 working days.', page: 2 },
    ],
    initial_messages: [
      {
        id: 'edu-q-1',
        role: 'user',
        text: 'What does this GR say about scholarship eligibility?',
      },
      {
        id: 'edu-a-1',
        role: 'assistant',
        status: 'ok',
        language: 'en',
        text:
          'To qualify for the State Higher Education Merit-cum-Means Scholarship, the applicant must be a Maharashtra domicile admitted via CAP, have an annual family income not exceeding Rs. 8,00,000/- certified by a Tehsildar, and maintain at least 75% attendance for renewal.\n\n' +
          'Required documents must be uploaded on the MahaDBT portal within 45 days of admission confirmation.',
        citations: [
          {
            gr_id: 'EDU-2024-CR-18',
            gr_number: 'EDU-2024/CR-18',
            page: 1,
            paragraph: 2,
            quote: 'Annual family income from all sources must not exceed Rs. 8,00,000/- ... Minimum 75% attendance is mandatory for renewal.',
            verified: true,
            highlight: [{ x0: 60, y0: 270, x1: 536, y1: 420 }],
          },
        ],
      },
    ],
    qa_entries: [
      {
        keywords: ['eligibility', 'income', 'attendance', 'document', 'cap', 'domicile'],
        language: 'en',
        answer:
          'Eligibility requires Maharashtra domicile, CAP admission in a recognised Higher Education institution, annual family income ≤ Rs. 8,00,000/-, and 75% minimum attendance for renewal. Documents must be uploaded on MahaDBT within 45 days of admission.',
        citations: [
          {
            page: 1,
            paragraph: 2,
            quote: 'Applicant must be a domicile of Maharashtra ... Annual family income must not exceed Rs. 8,00,000/-.',
            highlight: [{ x0: 60, y0: 270, x1: 536, y1: 485 }],
          },
        ],
      },
      {
        keywords: ['summarise', 'summarize', 'summary', 'benefit', 'tuition', 'deadline', 'timeline', 'mahadbt', 'dbt'],
        language: 'en',
        answer:
          'This GR reimburses 100% of tuition fees and 50% of approved examination fees directly into the student’s Aadhaar-seeded bank account via DBT in October and March. MahaDBT applications remain open from 15 July to 31 October each year.',
        citations: [
          {
            page: 2,
            paragraph: 1,
            quote: '100% of tuition fees and 50% of examination fees ... shall be reimbursed directly into the student’s Aadhaar-seeded bank account.',
            highlight: [{ x0: 58, y0: 112, x1: 538, y1: 268 }],
          },
        ],
      },
    ],
  },
  {
    gr_id: 'TE-2023-CR-42',
    gr_number: 'TE-2023/CR-42',
    gr_number_ascii: 'TE-2023/CR-42',
    gr_date: '2023-08-04',
    display_date: '04 Aug 2023',
    department: 'Technical Education',
    department_mr: 'तंत्र शिक्षण संचालनालय',
    short_title: 'Technical Education — Academic Calendar',
    subject: 'Uniform Academic Calendar for Engineering, Pharmacy & Architecture Institutions',
    subject_en: 'Uniform Academic Calendar for Engineering, Pharmacy & Architecture Institutions',
    language: 'en',
    num_pages: 2,
    pdf_path: '/mock-pdfs/TE-2023-CR-42.pdf',
    is_official: false,
    suggested_questions: [
      'When do odd and even semester classes and exams start?',
      'What are the minimum instructional days and attendance rules?',
      'Summarise this GR in five lines',
    ],
    summary_points: [
      { text: 'Applies to all AICTE/PCI/COA-approved degree and diploma institutions in Maharashtra.', page: 1 },
      { text: 'Odd semester classes start 01 August (exams 20 Nov–12 Dec); even semester starts 15 January (exams 05–28 May).', page: 1 },
      { text: 'Mandates at least 90 instructional days per semester and 75% attendance in theory and practicals.', page: 2 },
      { text: 'Schedules a 4-week summer industrial training window from 01 June to 30 June.', page: 2 },
    ],
    initial_messages: [],
    qa_entries: [
      {
        keywords: ['semester', 'exam', 'start', 'calendar', 'schedule', 'date', 'result', 'odd', 'even'],
        language: 'en',
        answer:
          'Odd semester classes begin on 01 August with theory exams from 20 November to 12 December. Even semester classes begin on 15 January with theory exams from 05 May to 28 May. Results must be declared within 30 days of the last exam.',
        citations: [
          {
            page: 1,
            paragraph: 2,
            quote: 'Commencement of Classes: Odd 01 August, Even 15 January. End-Semester Exams: 20 Nov–12 Dec / 05–28 May.',
            highlight: [{ x0: 60, y0: 255, x1: 536, y1: 425 }],
          },
        ],
      },
      {
        keywords: ['summarise', 'summarize', 'summary', 'attendance', 'days', 'training', 'internship'],
        language: 'en',
        answer:
          'Institutions must conduct a minimum of 90 instructional days per semester, and students need at least 75% attendance in theory and practicals separately. Third-year Engineering and Pharmacy students also have a mandatory 4-week summer internship window between 01 June and 30 June.',
        citations: [
          {
            page: 2,
            paragraph: 1,
            quote: 'Every institution must ensure a minimum of 90 instructional days per semester ... at least 75% attendance.',
            highlight: [{ x0: 58, y0: 112, x1: 538, y1: 270 }],
          },
        ],
      },
    ],
  },
];

export const DEPARTMENTS = ['All departments', 'Higher & Technical Education', 'Technical Education'];
export const YEARS = ['Year', '2026', '2024', '2023'];
export const LANGUAGES = [
  { value: 'all', label: 'मराठी / English' },
  { value: 'mr', label: 'मराठी (Marathi)' },
  { value: 'en', label: 'English' },
];
