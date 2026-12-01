cmake_minimum_required(VERSION 3.16)

project(DiningPointsBudget)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(CMAKE_AUTOMOC ON)
set(CMAKE_AUTOUIC ON)
set(CMAKE_AUTORCC ON)

# Retain SQL support from the course template for future persistence.
find_package(Qt6 COMPONENTS Widgets Sql Test Network REQUIRED)

# New model and test files are discovered automatically. UI files stay separate.
file(GLOB APP_SOURCES  CONFIGURE_DEPENDS src/*.cpp)
file(GLOB TEST_SOURCES CONFIGURE_DEPENDS tests/*.cpp)

set(PURCHASE_SOURCES UI/purchasespage.cpp UI/purchasespage.h UI/scumenu.cpp UI/scumenu.h
    UI/lunchcatalog.cpp UI/localaccounts.cpp UI/localaccounts.h
    UI/emailsender.cpp UI/emailsender.h
    UI/serverclient.cpp UI/serverclient.h
    UI/remoteaccounts.cpp UI/remoteaccounts.h
    UI/appstyle.cpp UI/appstyle.h)

# Main window and tab pages, shared by the app and the UI tests.
set(PAGE_SOURCES UI/mainui.cpp UI/mainui.h UI/mainui.ui UI/resources.qrc
    UI/authdialog.cpp UI/authdialog.h
    UI/friendspage.cpp UI/friendspage.h
    UI/planpage.cpp UI/planpage.h
    UI/chartspage.cpp UI/chartspage.h
    UI/profilepage.cpp UI/profilepage.h
    UI/profiletext.cpp UI/profiletext.h
    UI/formwidgets.cpp UI/formwidgets.h
    UI/appwindow.cpp UI/appwindow.h)

add_executable(app ${APP_SOURCES} UI/main.cpp ${PAGE_SOURCES} ${PURCHASE_SOURCES})
target_link_libraries(app PRIVATE Qt6::Widgets Qt6::Sql Qt6::Network)
target_include_directories(app PRIVATE src UI)

# Course tests cover models; keep view and controller sources out of this target.
# UI/main.cpp belongs only to app because doctest supplies its own main().
add_executable(test_build ${TEST_SOURCES} ${APP_SOURCES})
target_link_libraries(test_build PRIVATE Qt6::Widgets Qt6::Sql)
target_include_directories(test_build PRIVATE src tests)

enable_testing()
add_test(NAME test_build COMMAND test_build)

# Exercise the Qt widgets, saved accounts and menu parsing. Every tests/ui/*.cpp
# file is included; remaining_days_test.cpp supplies main() with a QApplication.
file(GLOB UI_TEST_SOURCES CONFIGURE_DEPENDS tests/ui/*.cpp)
add_executable(ui_tests ${UI_TEST_SOURCES} ${PURCHASE_SOURCES} ${APP_SOURCES} ${PAGE_SOURCES})
target_link_libraries(ui_tests PRIVATE Qt6::Widgets Qt6::Test Qt6::Network Qt6::Sql)
target_include_directories(ui_tests PRIVATE src UI tests)
add_test(NAME ui_tests COMMAND ui_tests)
set_tests_properties(ui_tests PROPERTIES ENVIRONMENT "QT_QPA_PLATFORM=offscreen")
