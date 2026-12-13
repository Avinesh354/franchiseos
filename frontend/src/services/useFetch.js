import { useCallback, useEffect, useState } from "react";
import api, { errorText } from "./api";

export default function useFetch(url) {
    const [state, setState] = useState({ url: null, data: null, error: "" });
    const [version, setVersion] = useState(0);
    const reload = useCallback(() => setVersion((v) => v + 1), []);

    useEffect(() => {
        let active = true;
        api.get(url)
            .then(({ data }) => active && setState({ url, data, error: "" }))
            .catch((error) => active && setState({ url, data: null, error: errorText(error) }));
        return () => { active = false; };
    }, [url, version]);

    return { ...state, reload };
}
