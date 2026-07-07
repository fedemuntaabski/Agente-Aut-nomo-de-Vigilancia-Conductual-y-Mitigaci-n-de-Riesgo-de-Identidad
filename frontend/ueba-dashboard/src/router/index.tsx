import { BrowserRouter, Routes, Route } from "react-router-dom";

import MainLayout from "../components/layouts/MainLayout";

import Dashboard from "../pages/Dashboard";
import Users from "../pages/Users";
import UserDetail from "../pages/UserDetail";

import { ROUTE_PATHS } from "./routes";
import Alerts from "../pages/Alerts";
import Model from "../pages/Model";
import Settings from "../pages/Settings";


export default function Router(){

    return (

        <BrowserRouter>

            <Routes>

                <Route element={<MainLayout/>}>

                    <Route
                        path={ROUTE_PATHS.dashboard}
                        element={<Dashboard/>}
                    />

                    <Route
                        path={ROUTE_PATHS.users}
                        element={<Users/>}
                    />

                    <Route
                        path={ROUTE_PATHS.userDetail}
                        element={<UserDetail/>}
                    />

                    <Route
                        path={ROUTE_PATHS.alerts}
                        element={<Alerts/>}
                    />

                    <Route
                        path={ROUTE_PATHS.model}
                        element={<Model/>}
                    />

                    <Route
                        path={ROUTE_PATHS.settings}
                        element={<Settings/>}
                    />

                </Route>

            </Routes>

        </BrowserRouter>

    );

}