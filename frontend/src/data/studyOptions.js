// Suggestions for the study step. Students can always type their own under "Other".

export const OTHER = 'Other';

// The calendar year this academic year began (September), as on the server.
export const academicYear = () => {
    const now = new Date();
    return now.getMonth() >= 8 ? now.getFullYear() : now.getFullYear() - 1;
};

export const UNIVERSITIES = {
    Ghana: [
        'Kwame Nkrumah University of Science and Technology (KNUST)',
        'University of Ghana (Legon)',
        'University of Cape Coast (UCC)',
        'University of Education, Winneba (UEW)',
        'University for Development Studies (UDS)',
        'University of Mines and Technology (UMaT)',
        'University of Energy and Natural Resources (UENR)',
        'University of Health and Allied Sciences (UHAS)',
        'University of Professional Studies, Accra (UPSA)',
        'Accra Technical University',
        'Kumasi Technical University',
        'Takoradi Technical University',
        'Ashesi University',
        'Academic City University',
        'Central University',
        'Valley View University',
        'GCTU (Ghana Communication Technology University)',
    ],
    Nigeria: [
        'Ahmadu Bello University (ABU)',
        'University of Nigeria, Nsukka (UNN)',
        'University of Lagos (UNILAG)',
        'University of Ibadan (UI)',
        'university of Jos (UNIJOS)',
        'Obafemi Awolowo University (OAU)',
        'University of Benin (UNIBEN)',
        'University of Ilorin (UNILORIN)',
        'University of Port Harcourt (UNIPORT)',
        'Nnamdi Azikiwe University (UNIZIK)',
        'Federal University of Technology, Owerri (FUTO)',
        'Lagos State University (LASU)',
    ],
};

export const PROGRAMMES = [
    'Accounting', 'Actuarial Science', 'Aerospace Engineering', 'Agribusiness Management',
    'Agricultural Engineering', 'Agriculture', 'Architecture', 'Banking and Finance',
    'Biochemistry', 'Biological Sciences', 'Biomedical Engineering', 'Business Administration',
    'Chemical Engineering', 'Chemistry', 'Civil Engineering', 'Communication Studies',
    'Computer Engineering', 'Computer Science', 'Construction Technology and Management',
    'Dentistry', 'Economics', 'Education', 'Electrical and Electronic Engineering',
    'English', 'Environmental Science', 'Food Science and Technology', 'Geography',
    'Geological Engineering', 'Geomatic Engineering', 'History', 'Hospitality and Tourism Management',
    'Human Resource Management', 'Industrial Engineering', 'Information Technology', 'Law',
    'Logistics and Supply Chain Management', 'Marketing', 'Materials Engineering', 'Mathematics',
    'Mechanical Engineering', 'Medical Laboratory Science', 'Medicine and Surgery', 'Metallurgical Engineering',
    'Microbiology', 'Mining Engineering', 'Nursing', 'Petroleum Engineering', 'Pharmacy',
    'Physics', 'Political Science', 'Psychology', 'Public Health', 'Sociology',
    'Statistics', 'Telecommunication Engineering', 'Veterinary Medicine',
];
