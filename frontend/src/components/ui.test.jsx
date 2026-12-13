import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { FormModal } from "./ui";

afterEach(cleanup);

test("a form opened before its options load still submits them", async () => {
    const onSubmit = vi.fn();
    const form = (options) => (
        <FormModal title="Move" fields={[{ name: "branch", label: "Branch", options }]} onSubmit={onSubmit} onClose={() => {}} />
    );
    const view = render(form([]));
    view.rerender(form([[7, "Adyar"]]));
    fireEvent.click(screen.getByText("Save"));
    await waitFor(() => expect(onSubmit).toHaveBeenCalledWith({ branch: 7 }));
});
