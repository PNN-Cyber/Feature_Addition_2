from enum import Enum


class District(str, Enum):
    adilabad = "adilabad"
    bhadradri_kothagudem = "bhadradri_kothagudem"
    hyderabad = "hyderabad"
    jagtial = "jagtial"
    jangaon = "jangaon"
    jayashankar_bhupalpally = "jayashankar_bhupalpally"
    jogulamba_gadwal = "jogulamba_gadwal"
    kamareddy = "kamareddy"
    karimnagar = "karimnagar"
    khammam = "khammam"
    komaram_bheem_asifabad = "komaram_bheem_asifabad"
    mahabubabad = "mahabubabad"
    mahabubnagar = "mahabubnagar"
    mancherial = "mancherial"
    medak = "medak"
    medchal_malkajgiri = "medchal_malkajgiri"
    mulugu = "mulugu"
    nagarkurnool = "nagarkurnool"
    nalgonda = "nalgonda"
    narayanpet = "narayanpet"
    nirmal = "nirmal"
    nizamabad = "nizamabad"
    peddapalli = "peddapalli"
    rajanna_sircilla = "rajanna_sircilla"
    ranga_reddy = "ranga_reddy"
    sangareddy = "sangareddy"
    siddipet = "siddipet"
    suryapet = "suryapet"
    vikarabad = "vikarabad"
    wanaparthy = "wanaparthy"
    warangal_rural = "warangal_rural"
    warangal_urban = "warangal_urban"
    yadadri_bhuvanagiri = "yadadri_bhuvanagiri"


class CollegeType(str, Enum):
    co_ed = "co-ed"
    women = "women"


class ManagementType(str, Enum):
    government = "government"
    government_autonomous = "government (autonomous)"
    private_aided = "private aided"
    private_aided_autonomous = "private aided (autonomous)"
    private_unaided = "private unaided"
    private_unaided_autonomous = "private unaided (autonomous)"
    railway_department = "railway department"
    university_autonomous = "university (autonomous)"
    university_college = "university college"


class Medium(str, Enum):
    arabic = "arabic"
    english = "english"
    telugu = "telugu"
    urdu = "urdu"


class Mode(str, Enum):
    regular = "regular"
    restructured = "restructured"
    self_financed = "self-financed"
