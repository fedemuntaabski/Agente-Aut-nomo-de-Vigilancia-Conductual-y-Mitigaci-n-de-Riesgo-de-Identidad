import {
    Drawer,
    List,
    ListItem,
    ListItemButton,
    ListItemText,
    Typography,
    Box
} from "@mui/material";


import {
    Link
} from "react-router-dom";

import { NAV_ITEMS } from "../../router/routes";


export default function Sidebar(){


    return (

        <Drawer

            variant="permanent"

            sx={{

                width:250,

                "& .MuiDrawer-paper":{
                    width:250,
                    boxSizing:"border-box",
                    background:"#111827"
                }

            }}

        >

            <Box
                sx={{
                    p:3
                }}
            >

                <Typography
                    variant="h6"
                >

                    UEBA Security

                </Typography>

            </Box>


            <List>

                    {
                        NAV_ITEMS.map(item=>(

                        <ListItem
                            key={item.name}
                            disablePadding
                        >

                            <ListItemButton
                                component={Link}
                                to={item.path}
                            >

                                <ListItemText
                                    primary={item.name}
                                />

                            </ListItemButton>

                        </ListItem>

                    ))
                }


            </List>


        </Drawer>

    );

}